# Robustness Rubric
- R1: resources are deterministically released.
- R2: shared-state operations and lock ordering are concurrency-safe.
- R3: retry/loop behavior is bounded and terminating.
- R4: async code does not block the event loop.
- R5: check/use and pagination/error paths do not silently lose work.
