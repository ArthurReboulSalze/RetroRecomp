"""The SHA-256 of each bundled arcade catalogue (stamps after 1.15.0, P2; Arthur, 7 December 2026).

An interface module: no stamp hashes it. A catalogue is checked against its pin here before anything is read from it
(`capcom_catalogue.load_catalogue`, `neogeo_catalogue.catalogue`), but its bytes are in no machine's stamp: each game hashes
only its own set's record (`catalogue_record`). When the pins lived in the stamped `*_catalogue.py` modules, one set added to
a catalogue moved the game stamp of every set of its machine twice (the file and the module that pinned it).
Whoever regenerates a catalogue writes its new pin here; tests/test_sliced_files.py checks every pin against its file.
"""

SHA256 = {
    'assets/cps1-catalogue.json': '82124090a1a6d30338a134319d9355903f5889f5925871da29a60730034f71fc',
    'assets/cps2-catalogue.json': 'cde0590fb55a434f2db90e71041722be2f27a850d38ab3405148a9e10c8da24e',
    'assets/gx400-catalogue.json': '70b7d9dae00e6d2361622d7c8c0856a50a1fed4a754f8332e9a17da8730ab9fe',
    'assets/konami-catalogue.json': 'f6e4ef05f3df2f3b23bc806924e6bbfe4967e9ac8c669f20c6c5c6ac7b3dfaaa',
    'assets/mitchell-catalogue.json': '1cffe0ec384cfbc61db4d9ee76882b7a9a52f66dd8e6a6f4835e48b0ee7d0467',
    'assets/neogeo-catalogue.json': '2e1df16d21ea9eab1705c9cb6baa2eae5ee65974f800da6de12ee9b502f7d80a',
    'assets/sys16-catalogue.json': 'aff621b49be9909547b1cdfa2dcca6a1ed9e900b2e66165bdf2d92a1c81b01b7',
    'assets/sys18-catalogue.json': '06ce50960b29edde919aab7186d49d1c98a18ddb210584cbe7b99db560429136',
    'assets/sys24-catalogue.json': '3a0bf5228fbd5f62b64b3169fc6b36d15624dbff10032eae48f2f59ff4c3cac2',
    'assets/sys32-catalogue.json': 'c5af5e8734d48b2008eb0e31f97cde64290e9710ca96577f27af2b53423c06f1',
    'assets/xboard-catalogue.json': '1ba5603d5d0b18f83b65ed942dfdcc94aadf13161a8916657cbb88bbf2b1711e',
    'assets/yboard-catalogue.json': 'c39535902136238c997a2ae05f992dc1fefec90123b8e49016917d7b8362f7d1',
}
