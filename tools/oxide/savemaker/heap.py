"""Has anything written outside its own memory? Read from the game's heaps.

The game carves its memory into heaps, and each heap into blocks that lie end
to end, every one with a 16-byte header: a mark for used or free, its size, and
links to the block before and after it in its list (the NitroSDK's expanded
heap). Code that writes past its own block lands on the next header, and the
game may freeze much later, when something else trusts that header. So a heap
whose blocks no longer lie end to end, or whose list breaks, is damage, caught
before it shows.
"""

import struct

BASE, SIZE = 0x02000000, 0x400000
HEAP, FREE, USED = 0x45585048, 0x4652, 0x5544   # 'EXPH', 'FR' and 'UD', as the SDK writes them
MAX_HEAPS = 24                                  # HeapInfo.maxHeaps, after five pointers and two counts
START, END, FREE_LIST, USED_LIST = 24, 28, 36, 44
HEADER = 16


def heaps(ram, info):
    """Every heap in use in a picture of main memory, as (address, faults).
    `info` is where the build keeps sHeapInfo; a heap that has been given back
    leaves its mark behind, so the game's own list says which still count."""
    def word(at):
        return struct.unpack_from("<I", ram, at - BASE)[0] if BASE <= at <= BASE + len(ram) - 4 else 0

    for i in range(word(info + MAX_HEAPS) & 0xFFFF):
        here = word(word(info) + 4 * i)
        if not here:
            continue
        start, end = word(here + START), word(here + END)
        if word(here) != HEAP or not here < start < end <= BASE + SIZE:
            yield here, ["its own header is gone"]
            continue
        blocks, faults = [], []
        for mark, head in ((FREE, FREE_LIST), (USED, USED_LIST)):
            block, before = word(here + head), 0
            while block:
                if not start <= block < end or word(block) & 0xFFFF != mark or word(block + 8) != before:
                    faults.append(f"the list breaks at {block:#x}, after {before:#x}")
                    break
                room = word(block) >> 24 & 0x7F         # left empty in front, to line the block up
                blocks.append((block - room, block + HEADER + word(block + 4)))
                before, block = block, word(block + 12)
        edge = start
        for low, high in sorted(blocks):
            if low != edge:
                faults.append(f"{'an overlap' if low < edge else 'a hole'} at {low:#x}, expected {edge:#x}")
                break
            edge = high
        else:
            if edge != end:
                faults.append(f"the last block ends at {edge:#x}, not {end:#x}")
        yield here, faults


def damage(ram, info):
    """The faults of the heaps that have any, one line each; [] when all is well."""
    return [f"heap {here:#x}: {faults[0]}" for here, faults in heaps(ram, info) if faults]
