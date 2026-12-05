#pragma once

#include "graphics/host_gpu/renderer/syncToggle.h"

namespace Libs::Graphics {

// The deadline also advances collection during loading screens that have stopped presenting.
class EvictionInterval {
public:
	bool Defer(uint64_t frame, uint64_t bytes, const char* cache) {
		if (!SyncToggle::EvictionIntervalWindow()) {
			return false;
		}
		const auto now = std::chrono::steady_clock::now();
		const bool grew = bytes > m_bytes && bytes - m_bytes >= (32ull << 20);
		if (frame == m_frame && now < m_deadline && !grew) {
			if (++m_deferred % 1024 == 1) {
				std::fprintf(stderr, "[eviction-interval] %s deferred scans=%llu\n", cache,
				             static_cast<unsigned long long>(m_deferred));
			}
			return true;
		}
		m_frame = frame;
		m_bytes = bytes;
		m_deadline = now + std::chrono::milliseconds(24);
		return false;
	}

private:
	uint64_t m_frame = 0;
	uint64_t m_bytes = 0;
	uint64_t m_deferred = 0;
	std::chrono::steady_clock::time_point m_deadline {};
};

} // namespace Libs::Graphics
