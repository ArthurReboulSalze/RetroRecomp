# Linux desktop integration dependencies

Linux builds use SecretStorage 3.5.0 (BSD 3-Clause) for the desktop Secret
Service (protected cover accounts). SecretStorage uses Jeepney (MIT),
cryptography (Apache 2.0 or BSD), cffi (MIT), and pycparser (BSD).

The Linux packaging script includes the complete notices distributed by each
installed Python package in `third-party-runtime/` inside the converter.
Drag and drop is the window's own (winit, see [Rust-window.md](Rust-window.md)).

Sources:
- https://github.com/mitya57/secretstorage
- https://github.com/takluyver/jeepney
- https://github.com/pyca/cryptography
- https://cffi.readthedocs.io/
- https://github.com/eliben/pycparser
