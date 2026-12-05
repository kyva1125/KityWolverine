#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>

namespace Libs::Graphics {

// Graphics-queue copies are recorded in submission order. An entry may enclose gaps
// between its copies; that can only make a reader wait longer.
class DownloadTickHistory {
public:
	void Record(uint64_t begin, uint64_t end, uint64_t tick) {
		m_overwritten_tick = std::max(m_overwritten_tick, m_entries[m_next].tick);
		m_entries[m_next] = {begin, end, tick};
		m_next = (m_next + 1) % m_entries.size();
	}

	[[nodiscard]] uint64_t WaitTick(uint64_t begin, uint64_t end, uint64_t fallback) const {
		if (begin >= end || m_overwritten_tick >= fallback) {
			return fallback;
		}
		uint64_t latest_match = 0;
		for (const auto& entry: m_entries) {
			if (begin < entry.end && entry.begin < end) {
				latest_match = std::max(latest_match, entry.tick);
			}
		}
		// The missing entries may have touched these bytes too. The caller only uses
		// this to shorten an existing wait and rechecks the page after publication.
		return latest_match == 0 ? fallback
		                         : std::min(fallback, std::max(latest_match, m_overwritten_tick));
	}

private:
	struct Entry {
		uint64_t begin = 0, end = 0, tick = 0;
	};
	std::array<Entry, 64> m_entries {};
	std::size_t m_next = 0;
	uint64_t m_overwritten_tick = 0;
};

} // namespace Libs::Graphics
