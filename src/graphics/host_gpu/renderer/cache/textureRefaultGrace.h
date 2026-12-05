#pragma once

#include <array>
#include <cstddef>
#include <cstdint>

namespace Libs::Graphics {

// A range is a hint for eviction order only. The texture cache still creates, uploads and
// tracks the new image normally. Reservations belong to individual registered image slots.
class TextureRefaultGrace {
public:
	static constexpr uint64_t MinBytes = 4ull << 20;
	static constexpr uint64_t Capacity = 96ull << 20;

	void RecordEviction(uint64_t address, uint64_t size, uint64_t clock) {
		if (Eligible(size)) {
			m_recent[m_cursor] = {address, size, clock};
			m_cursor = (m_cursor + 1) % m_recent.size();
		}
	}

	bool ConsumeEviction(uint64_t address, uint64_t size, uint64_t clock) {
		if (!Eligible(size)) return false;
		bool matched = false;
		for (auto& entry: m_recent) {
			if (entry.address == address && entry.size == size) {
				matched |= clock - entry.clock <= 2;
				entry = {};
			}
		}
		return matched;
	}

	bool Reserve(size_t image, uint64_t allocation_bytes, uint64_t clock) {
		if (allocation_bytes == 0 || allocation_bytes > Capacity) return false;
		Reservation* available = nullptr;
		uint64_t used = 0;
		for (auto& slot: m_reserved) {
			if (slot.bytes && (clock - slot.clock > 2 || slot.image == image)) slot = {};
			if (slot.bytes == 0) available = &slot;
			used += slot.bytes;
		}
		if (!available || allocation_bytes > Capacity - used) return false;
		*available = {image, allocation_bytes, clock};
		return true;
	}

	[[nodiscard]] bool Keep(size_t image, uint64_t clock) const {
		for (const auto& slot: m_reserved) {
			if (slot.bytes && slot.image == image && clock - slot.clock <= 2) return true;
		}
		return false;
	}

	void Forget(size_t image) {
		for (auto& slot: m_reserved) {
			if (slot.bytes && slot.image == image) slot = {};
		}
	}

private:
	static constexpr bool Eligible(uint64_t size) { return size >= MinBytes && size <= Capacity; }
	struct Eviction { uint64_t address, size, clock; };
	struct Reservation { size_t image; uint64_t bytes, clock; };
	std::array<Eviction, 64> m_recent {};
	std::array<Reservation, 8> m_reserved {};
	size_t m_cursor = 0;
};

} // namespace Libs::Graphics
