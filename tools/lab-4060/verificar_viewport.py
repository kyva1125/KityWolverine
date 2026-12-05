"""Exercise the viewport patch's C++ functions against a recording driver without a GPU."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
if not (REPO / "src/graphics").is_dir():
    REPO = REPO / "KityWolverine"
RENDER = "src/graphics/host_gpu/renderer/"


def git_source(revision, file):
    return subprocess.check_output(
        ["git", "-C", str(REPO), "show", f"{revision}:{RENDER}{file}"],
        encoding="utf-8",
    )


def function(text, signature):
    # These methods' closing braces are on their own line at the declaration's indentation.
    lines = text.splitlines()
    start, = [i for i, line in enumerate(lines) if line.lstrip().startswith(signature)]
    indent = lines[start][: len(lines[start]) - len(lines[start].lstrip())]
    end = lines.index(indent + "}", start + 1)
    return "\n".join(lines[start:end + 1])


def generated_source(revision, test_mutations):
    context = git_source(revision, "context.cpp")
    scheduler = git_source(revision, "commandScheduler.cpp")
    recorder = git_source(revision, "commandRecorder.h")
    render = git_source(revision, "render.h")
    source = (HERE / "viewport_fixture.cpp.in").read_text(encoding="utf-8")
    members = [line for line in render.splitlines()
               if any(name in line for name in ("m_viewport_scissor_valid", "m_guest_viewports;", "m_guest_scissors;"))]
    if len(members) != 3:
        raise ValueError("Las variables de la caché cambiaron. Revisar la interfaz del fixture.")
    inlines = "\n".join(function(recorder, sig) for sig in
                        ("void setViewportWithCount(", "void setScissorWithCount("))
    funcs = [
        function(context, "bool CommandBuffer::IsInvalid()"),
        function(context, "CommandRecorder CommandBuffer::Recorder()"),
        function(context, "void CommandBuffer::SetGuestViewportsAndScissors("),
        function(context, "void CommandBuffer::Begin()"),
        function(context, "void CommandBuffer::End()"),
    ]
    for text, sig, mutant in [
        (context, "vk::CommandBuffer CommandBuffer::Handle()", "raw-direct"),
        (scheduler, "vk::CommandBuffer CommandScheduler::DrainRecording()", "raw-drain"),
        (scheduler, "CommandBuffer& CommandScheduler::BeginCommand()", "new-command"),
    ]:
        body = function(text, sig)
        if test_mutations:
            assignment = ("m_command." if text is scheduler else "") + "m_viewport_scissor_valid = false;"
            if body.count(assignment) != 1:
                raise ValueError(f"El punto de mutación cambió en {sig}")
            body = body.replace(assignment, f'if (!mutant("{mutant}")) {assignment}')
        funcs.append(body)
    return (source.replace("/* CACHE_MEMBERS */", "\n".join(members))
                  .replace("/* RECORDER_METHODS */", inlines)
                  .replace("/* PRODUCTION_METHODS */", "\n\n".join(funcs)))


def run(exe, mode, mutation=None):
    env = os.environ.copy()
    env.pop("KYTY_RECORD_DRAIN_STACKS", None)
    env.pop("VIEWPORT_TEST_MUTANT", None)
    if mode is None:
        env.pop("KYTY_VIEWPORT_CACHE", None)
    else:
        env["KYTY_VIEWPORT_CACHE"] = mode
    if mutation:
        env["VIEWPORT_TEST_MUTANT"] = mutation
    expected = "cache" if mode in ("1", "stats") else "baseline"
    return subprocess.run([str(exe), expected], env=env, capture_output=True, text=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default="26883c4d")
    parser.add_argument("--check-mutants", action="store_true")
    args = parser.parse_args()
    compiler = shutil.which("g++")
    if not compiler:
        raise SystemExit("Se requiere g++ con C++20.")
    with tempfile.TemporaryDirectory(prefix="wolverine-viewport-") as temp:
        work = Path(temp)
        cpp, exe = work / "verify.cpp", work / "verify.exe"
        for testing_mutations in ([False, True] if args.check_mutants else [False]):
            cpp.write_text(generated_source(args.revision, testing_mutations), encoding="utf-8")
            subprocess.run([compiler, "-std=c++20", "-O0", "-pthread",
                            "-I", str(REPO / "3rdparty/Vulkan-Headers/include"),
                            str(cpp), "-o", str(exe)], check=True)
            if not testing_mutations:
                for mode in [None, "0", "1", "stats"]:
                    result = run(exe, mode)
                    if result.returncode:
                        raise RuntimeError(f"modo={mode}: {result.stderr}")
                    print(f"modo={mode or 'sin variable'}: {result.stdout.strip()}", flush=True)
                continue
            for mutation, witness in [("raw-direct", "handle/direct"), ("raw-drain", "drain/direct"),
                                      ("new-command", "nuevo/threaded")]:
                result = run(exe, "1", mutation)
                if result.returncode != 1 or witness not in result.stderr:
                    raise RuntimeError(f"Faltó el testigo para {mutation}: {result.stderr}")
                print(f"Mutación {mutation} detectada en {witness}", flush=True)


if __name__ == "__main__":
    main()
