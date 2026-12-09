"""Build private selective PGO variants in the existing Frank Release configuration."""
import argparse
import hashlib
import json
import msvcrt
from pathlib import Path
import re
import shutil
import subprocess


SOURCE = Path(__file__).resolve().parents[2]
LAB = SOURCE / "_Build/bench-4060/pgo"
BUILD = SOURCE / "_Build/local-rel"
HOOK = Path(__file__).with_name("pgo-selectivo.cmake")
EXE = BUILD / "kyty_emulator.exe"
PGO_KEYS = ("CMAKE_PROJECT_TOP_LEVEL_INCLUDES", "KITY_LAB_PGO_MODE", "KITY_LAB_PGO_INPUT")
MARKERS = {
    "graphicsRun": "ThreadRunRole@GuestGpu", "bufferCache": "ObtainBuffer@BufferCache",
    "renderDraw": "PrepareDrawRenderState@RenderExecutor", "descriptors": "CommitBindings@RenderExecutor",
}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def cache():
    return dict(re.findall(r"^([^/#:\n][^:\n]*):[^=\n]+=(.*)$",
                           (BUILD / "CMakeCache.txt").read_text("utf-8"), re.M))


def output(args):
    return subprocess.check_output(args, cwd=SOURCE, encoding="utf-8", errors="replace").strip()


def toolchain(values):
    if Path(values["CMAKE_HOME_DIRECTORY"]).resolve() != SOURCE or (
            values["CMAKE_GENERATOR"], values["CMAKE_BUILD_TYPE"]) != ("Ninja", "Release"):
        raise ValueError("Expected the configured Frank Ninja Release build")
    if values.get("KYTY_PGO_GENERATE", "OFF").upper() not in ("OFF", "FALSE", "0", "") or values.get("KYTY_PGO_USE"):
        raise ValueError("Global PGO is already configured in local-rel")
    compiler = Path(values["CMAKE_CXX_COMPILER"])
    profdata = compiler.with_name("llvm-profdata.exe")
    if compiler.name.lower() != "clang-cl.exe" or "LLVM version 21." not in output([profdata, "--version"]):
        raise ValueError("Expected the local clang-cl and LLVM 21 llvm-profdata pair")
    linker = Path(values["CMAKE_LINKER"])
    vcvars = next(p / "Common7/Tools/VsDevCmd.bat" for p in linker.parents if (p / "Common7/Tools/VsDevCmd.bat").is_file())
    # Match the regular Release build. Its pinned linker can be older than the active STL.
    command = f'call "{vcvars}" -arch=amd64 -host_arch=amd64 >nul && set'
    # cmd parses everything after /c itself, rather than applying CRT argv quoting.
    result = subprocess.check_output("cmd.exe /d /u /c " + command).decode("utf-16-le")
    env = {s.split("=", 1)[0]: s.split("=", 1)[1] for s in result.splitlines() if "=" in s and not s.startswith("=")}
    msvc = Path(env["VCToolsInstallDir"])
    runtime = msvc / "lib/x64/clang_rt.profile-x86_64.lib"
    if not runtime.is_file():
        raise FileNotFoundError(runtime)
    return profdata, runtime, env


def native_signature(values):
    inputs = ["src", "CMakeLists.txt", "cmake", "3rdparty", "assets"]
    tree = output(["git", "ls-tree", "HEAD", "--", *inputs])
    diff = subprocess.check_output(["git", "diff", "HEAD", "--binary", "--", *inputs], cwd=SOURCE)
    untracked = output(["git", "ls-files", "--others", "--exclude-standard", "--", *inputs]).splitlines()
    local = [(p, digest(SOURCE / p)) for p in sorted(untracked)]
    flags = {k: v for k, v in values.items() if k.startswith(("KYTY_", "CMAKE_CXX_", "CMAKE_C_", "CMAKE_EXE_LINKER_FLAGS"))
             or k in ("CMAKE_BUILD_TYPE", "CMAKE_GENERATOR", "CMAKE_LINKER")}
    config = json.dumps([tree, local, flags, digest(HOOK)], sort_keys=True).encode()
    return hashlib.sha256(config + diff).hexdigest()


def snapshot(run, name):
    checksum = digest(EXE)
    dest = run / name / checksum
    dest.mkdir(parents=True, exist_ok=True)
    for original in (EXE, EXE.with_suffix(".pdb")):
        if original.is_file():
            copy = dest / original.name
            if not copy.exists() or digest(copy) != digest(original):
                shutil.copyfile(original, copy)
    binary = dest / EXE.name
    if digest(binary) != checksum:
        raise ValueError(f"Binary changed during snapshot: {EXE}")
    return {"binary": str(binary), "sha256": checksum}


def cmake(args, env):
    subprocess.run(["cmake", *args], cwd=SOURCE, env=env, check=True)


def build(env):
    cmake(["--build", str(BUILD), "--target", "kyty_emulator", "--parallel", "6"], env)


def check_flags(mode):
    profiled, dumpers = set(), set()
    source = None
    with (BUILD / "build.ninja").open(encoding="utf-8") as rules:
        for line in rules:
            if line.startswith("build "):
                obj = re.match(r"build CMakeFiles/kyty_emulator\.dir/(.+\.cpp)\.obj:", line.replace("\\", "/"))
                source = Path(obj[1]).stem if obj else None
            elif source and line.startswith("  FLAGS =") and "-fprofile-instr-" in line:
                expected = "-fprofile-instr-generate" if mode == "generate" else "-fprofile-instr-use="
                if mode == "normal" or expected not in line:
                    raise ValueError(f"Unexpected PGO flags for {source}")
                profiled.add(source)
            elif source and line.startswith("  DEFINES =") and "KYTY_PGO_GENERATE=1" in line:
                dumpers.add(source)
    if profiled != (set(MARKERS) if mode != "normal" else set()) or dumpers != ({"main"} if mode == "generate" else set()):
        raise ValueError(f"Unexpected PGO selection in {mode}: profiled={profiled}, dumpers={dumpers}")


def restore(env):
    current = cache()
    current_hook = current.get(PGO_KEYS[0])
    if current_hook and Path(current_hook).resolve() != HOOK:
        raise ValueError("A different top-level hook owns this configuration")
    cmake(["-S", str(SOURCE), "-B", str(BUILD), *["-U" + k for k in PGO_KEYS]], env)
    check_flags("normal")
    build(env)


def variant(run, mode, value, env):
    try:
        cmake(["-S", str(SOURCE), "-B", str(BUILD), f"-D{PGO_KEYS[0]}:FILEPATH={HOOK.as_posix()}",
               f"-D{PGO_KEYS[1]}:STRING={mode}", f"-D{PGO_KEYS[2]}:FILEPATH={value.as_posix()}"], env)
        check_flags(mode)
        build(env)
        return snapshot(run, "trainer" if mode == "generate" else "optimized")
    finally:
        restore(env)


def merge(raw, run, manifest, profdata):
    raw = raw.resolve(strict=True)
    trainer = manifest["trainer"]
    if digest(Path(trainer["binary"])) != trainer["sha256"] or (
            raw.parent / "sha256-binario.txt").read_text("utf-8-sig").strip().lower() != trainer["sha256"]:
        raise ValueError("The private run must contain the archived trainer's SHA-256")
    profile_env = dict(s.split("=", 1) for s in (raw.parent / "perfil.txt").read_text("utf-8-sig").splitlines() if "=" in s)
    if Path(profile_env.get("KYTY_PGO_FILE", "")).resolve() != raw or profile_env.get("KYTY_FSR3_FG") != "0":
        raise ValueError("Profile path or frame-generation configuration differs from the training run")
    if not (raw.parent / "seguimiento-fin.png").is_file() or not (raw.parent / "seguimiento-ventana.txt").is_file():
        raise ValueError("Missing completed combat window")
    raw_hash = digest(raw)
    merged = run / f"{raw_hash}.profdata"
    subprocess.run([profdata, "merge", "-o", merged, raw], check=True)
    if digest(raw) != raw_hash:
        raise ValueError("The training profile changed during merge")
    coverage = {}
    for source, marker in MARKERS.items():
        shown = output([profdata, "show", "--counts", f"--function={marker}", merged])
        counts = [int(x) for x in re.findall(r"Function count:\s*(\d+)", shown)]
        if marker not in shown or not any(counts):
            raise ValueError(f"No positive function counter for {source}: {marker}")
        coverage[source] = max(counts)
    return merged, {"raw": str(raw), "raw_sha256": raw_hash, "merged": str(merged),
                    "merged_sha256": digest(merged), "llvm": output([profdata, "--version"]), "function_counts": coverage}


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("check", "train", "optimize", "restore"))
    parser.add_argument("run", nargs="?")
    parser.add_argument("--profile", type=Path)
    args = parser.parse_args()
    if args.stage in ("train", "optimize") and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", args.run or ""):
        parser.error("A short run name is required")
    if (args.stage == "optimize") != bool(args.profile):
        parser.error("Use --profile only for optimize")
    values = cache()
    profdata, runtime, env = toolchain(values)
    if args.stage == "check":
        print("LLVM", profdata, "\nRuntime", runtime, "\nNative signature", native_signature(values))
        return
    LAB.mkdir(parents=True, exist_ok=True)
    with (LAB / ".pgo.lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        if args.stage == "restore":
            restore(env)
            return
        if any(values.get(k) for k in PGO_KEYS):
            raise ValueError("Run restore to finish the previous stage")
        run = LAB / args.run
        run.mkdir(exist_ok=True)
        manifest_path = run / "manifest.json"
        manifest = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else {}
        signature = native_signature(values)
        if args.stage == "train":
            if "trainer" in manifest:
                raise ValueError("This run already has a trainer. Use a new run name for new training")
            if "original" not in manifest:
                manifest["original"] = snapshot(run, "original")
            manifest["native_signature"] = signature
            manifest["control_revision"] = output(["git", "rev-parse", "HEAD"])
            save(manifest_path, manifest)
            build(env)
            manifest["control"] = snapshot(run, "control")
            save(manifest_path, manifest)
            manifest["trainer"] = variant(run, "generate", runtime, env)
        else:
            if manifest.get("native_signature") != signature or "trainer" not in manifest:
                raise ValueError("The trainer must match the native source and configuration")
            if digest(Path(manifest["control"]["binary"])) != manifest["control"]["sha256"]:
                raise ValueError("The archived control changed")
            data, manifest["profile"] = merge(args.profile, run, manifest, profdata)
            manifest["optimized"] = variant(run, "use", data, env)
            manifest["optimized_revision"] = output(["git", "rev-parse", "HEAD"])
        save(manifest_path, manifest)
        print(manifest_path)
        print(json.dumps(manifest["trainer" if args.stage == "train" else "optimized"], indent=2))


if __name__ == "__main__":
    main()
