## Sega Saturn: the sound processor is checked too (1.20.0)

- A conversion already ran stretches of both SH-2's native code again on the interpreter, from the same state. It now does the same with the sound 68000, one instruction at a time, on a sample of the route; a different result refuses the
  conversion. An instruction of the same result in another number of cycles is counted in the report.
- **What moves:** the Sega Saturn's stamp only.
