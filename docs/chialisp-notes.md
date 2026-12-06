[Back to the README](../README.md)

# Notes for Chialisp authors

These traps cost time. A test suite does not find them unless it also reads the output of the program.

- **A number can be a name.** In classic Chialisp, the literal `66` is the character `B`. A parameter that is called `B` replaces the number. The program then put the value of `B` where the opcode of `SEND_MESSAGE` belongs. The first payment of the early community design failed because of this. Do not use one-letter names. A lint test enforces it.
- **The literal `64` is `@`.** The compiler reads `@` as the whole environment, so `(list 64 X)` gives a list as an opcode. Write `(q . 64)`. The lint enforces it.
- **A tuple inside a tuple in a parameter list binds the wrong values.** Unpack one level at a time.
- **Look at the evaluated conditions of each new path.** Source that reads correctly can compile to something else.
- A test that only checks "not accepted" can pass for the wrong reason. The tests here check the exact error code.
