# For coding agents and assistants

RetroRecomp turns a player's own game dumps into standalone Windows or Linux
executables. Start here, then read only the page you need.

| You want to | Read |
|---|---|
| Understand the repository, run the checks that need no ROM, avoid the pitfalls | [docs/AGENTS_GUIDE.md](docs/AGENTS_GUIDE.md) |
| Drive the converter from the command line | [docs/COMMAND_LINE.md](docs/COMMAND_LINE.md#driving-retro-recomp-with-an-ai-agent) |
| Follow the development rules | [docs/STANDARDS.md](docs/STANDARDS.md) |
| See how the code is laid out | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Know what is supported, and how well | [docs/QUALIFICATION.md](docs/QUALIFICATION.md) |
| Find any other page | [docs/INDEX.md](docs/INDEX.md) |

Four rules that matter most:

- No ROM, disc image, BIOS, key or converted game in the repository, in an
  issue or in a pull request.
- Interpreter use is always counted and shown. Native code, CPU fidelity,
  hardware fidelity, gameplay validation and physical latency stay separate.
  Never write "exact" or "zero latency" without proof.
- Run the checks of the guide before you propose a change, and say what you
  did not run.
- Do not push, publish or release without being asked.
