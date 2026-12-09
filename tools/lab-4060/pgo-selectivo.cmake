# Private CMAKE_PROJECT_TOP_LEVEL_INCLUDES hook. Third-party targets keep their normal flags.
function(kity_lab_pgo)
	if(NOT TARGET kyty_emulator)
		message(FATAL_ERROR "PGO: kyty_emulator target missing")
	endif()
	if(NOT CMAKE_CXX_COMPILER_ID STREQUAL "Clang" OR NOT CMAKE_CXX_COMPILER_FRONTEND_VARIANT STREQUAL "MSVC")
		message(FATAL_ERROR "PGO: expected clang-cl")
	endif()
	if(KYTY_PGO_USE OR KYTY_PGO_GENERATE)
		message(FATAL_ERROR "PGO: disable the whole-project PGO options")
	endif()
	set(hot
		"${CMAKE_SOURCE_DIR}/src/graphics/guest_gpu/graphicsRun.cpp"
		"${CMAKE_SOURCE_DIR}/src/graphics/host_gpu/renderer/cache/bufferCache.cpp"
		"${CMAKE_SOURCE_DIR}/src/graphics/host_gpu/renderer/renderDraw.cpp"
		"${CMAKE_SOURCE_DIR}/src/graphics/host_gpu/renderer/pipeline/descriptors.cpp")
	if(KITY_LAB_PGO_MODE STREQUAL "generate" AND EXISTS "${KITY_LAB_PGO_INPUT}")
		set_property(SOURCE ${hot} APPEND PROPERTY COMPILE_OPTIONS -fprofile-instr-generate)
		set_property(SOURCE "${CMAKE_SOURCE_DIR}/src/main.cpp" APPEND PROPERTY COMPILE_DEFINITIONS KYTY_PGO_GENERATE=1)
		# The existing target uses the plain target_link_libraries signature.
		target_link_libraries(kyty_emulator "${KITY_LAB_PGO_INPUT}")
		target_link_options(kyty_emulator PRIVATE /NODEFAULTLIB:clang_rt.profile.lib)
	elseif(KITY_LAB_PGO_MODE STREQUAL "use" AND EXISTS "${KITY_LAB_PGO_INPUT}")
		set_property(SOURCE ${hot} APPEND PROPERTY COMPILE_OPTIONS "-fprofile-instr-use=${KITY_LAB_PGO_INPUT}"
		             -Werror=profile-instr-out-of-date)
	else()
		message(FATAL_ERROR "PGO: expected generate + runtime or use + merged profile")
	endif()
endfunction()

cmake_language(DEFER CALL kity_lab_pgo)
