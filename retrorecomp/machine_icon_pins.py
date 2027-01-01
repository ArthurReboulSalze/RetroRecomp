"""Which picture of Arthur's icon set stands for each machine, and the commit of the set it is read from.

Data only, in no stamp (stamp_inputs.JUDGE_MODULES): an icon's place and digest are presentation, as a cover's are, so
adding or changing one moves no machine's stamp and makes no export out of date; a game converted afterwards takes the
new picture. machine_icons fetches, checks and serves them.
"""

COMMIT = '54dbceae8b325ef4afb320fd7cc7aef6b98ddd11'

# Machine id -> (file of the set, SHA-256).
# tests/test_machine_icons.py fails when a profile has none and is not named there.
ICONS = {
    'sms': ('Master-System.png', '4a7236bf1b8dd231f9756335bf61065296d1526b1b647416b02258a8e145df4b'),
    'gg': ('Game-Gear.png', 'b5dbb878aa251de4b2aa405415ff466523a73ead163ddab28404b7e44a47d3ba'),
    'gb': ('Game-Boy.png', '7b902228061a6ce1346a9c1dcc6e8c78a8e673201af28724e0e8dfe5ed07d056'),
    'gbc': ('Game-Boy-Color.png', '134e74287abee2ca6a4a2192ce1a10bd34fd6920d7af242e1064784bf87036c8'),
    'gba': ('Game-Boy-Advance.png', '96862f33a355f0ff37557dccaf0e13ec344857b00eda973c396d272771bedb41'),
    'nes': ('NES.png', 'f2fc2a428f48dcbed89ffc2ee8f92a498df62fea17d47955fa07e30aed66e40f'),
    'snes': ('Super-Nintendo.png', '51d2e3771c6bcb604a5da1d1d8c909ff0dd8ecf17e25d8a4632bd96608fe1fc6'),
    'n64': ('Nintendo-64.png', 'ba019bc151427628039607c95c474ad0c17294002d6edea78cb162d3acc7c232'),
    'md': ('Mega-Drive.png', '3d8e9c2fa5ccccc7e1ceeee43f84ca4efd0f6ef9cfdc03bf7fe250ea66c39d2e'),
    'megacd': ('Mega-CD.png', '14a9d032e5f4de852b1ba6cc276ea792368701766afdb3f18f106373092753aa'),
    's32x': ('32X.png', '4a001eae84195f4ec71ab440f6770835e9ee4fa9c2c681931166971bc3b528f0'),
    'saturn': ('Saturn.png', 'da396e9c985db1f6e67864eac06e1ac7f63955360c64b64919609acda3eacac7'),
    'cdi': ('CD-i.png', 'e43f19614a5f7cdcab5cd983be2cc240498189f2d907d8244d623cdfffc47fa0'),
    'sys18': ('System-18.png', 'cf66508a48e6307f10036cf92417985d7ab05d3bdd0a2527258721b063800ecd'),
    'sg1000': ('SG-1000.png', '942e88f7423bad5f3ac488045c4762974605ea2957336a4f34f64098b5a577ec'),
    'coleco': ('ColecoVision.png', '12d0f943e5fefe02431e0f5502d6932e50e7d9bb39fb313afdfdd4881806e58e'),
    'pce': ('PC-Engine.png', '419f0a20804632419b243491d6bf34e3305f929e7d1d7188d8158174273badb1'),
    'pcecd': ('PC-Engine-CD.png', '7bbd427f38781ee373d44e48c3e776c171fac3fd8d7bf86337acd8a2b217ebc5'),
    'psx': ('PlayStation.png', '8ef26e7aea0a83a1462dbdff516ec6fbbe96f4816422e12aeb12c4738d66512a'),
    'ng': ('Neo-Geo.png', '2b666dc6aefa2d259f3fa3c68e95d7ff7370930b8bddade4d5be1b4b8de27c26'),
    'cps1': ('CPS-1.png', 'e87568f425ed27472f340572994c37bb03720cf65414b4de54e204df38cd87d1'),
    'cps2': ('CPS-2.png', 'ffba99f182efcb1f70979786c4ca0ee5180c91f1691f2da42bf314b770de7b2e'),
    'sys16': ('System-16.png', 'bce3a83dc791756fd98fd8c51c4aed5f08628dd35f6a98cf9878a2b2502685da'),
    'sys24': ('System-24.png', 'c4b03e10ec60114aeab9a5f0354b438a323b25c56d450822097e85b0cbe22cda'),
    'sys32': ('System-32.png', 'd150df5e7b8d48339619b845084369e0df33b17f51c8901fcc7e05697fdfeb76'),
    'xboard': ('X-Board.png', '231c6770c1defd15ac2fc80adcb3e6e91097e50f2dba99756f0d0f7985bbc261'),
    'yboard': ('Y-Board.png', 'e97e1555dac3df0678ffd08ad9ebb1107f34e6c0f6e690c3417e7bc701360959'),
    'gx400': ('GX400.png', 'd9f3bcba50eb70de2e1a9db171ccb02861c86bd412cd1d9da64e23c4898587f0'),
    'konami': ('Konami-68000.png', '9b5278329466e3efd880119aed04609e75c9681a4227ad621a2139d3a674c3a9'),
    'mitchell': ('Mitchell.png', '70b5d7e1d222212d422a42d388d98c77521c47a17e5cc8c6d9cd84cf99a156f5'),
    'amiga': ('Commodore-Amiga.png', 'a60e3cf3acc306c84a76cdd77680342c21d6adfdd8930b775ccf117e9752b43e'),
    'a1200': ('Commodore-Amiga-1200.png', '580eb317d7fe2caa44a2bb7475902f40c7fec43090fc6a9be18677b2a27e50a3'),
    'cd32': ('Commodore-Amiga-CD32.png', 'dc8d22806d9458f56e0b5858a9305ba76b8ffd8b6c7afdc2b42ac56f4622eb5f'),
    'cdtv': ('Commodore-CDTV.png', 'be77d8b2d3e5822f00d9b64b147b33f9945a13b7f1a603f663ed71fa60a4fe68'),
    'c64': ('Commodore-64.png', 'fc8af96b916f85d37be3883e2b95261f47ed849341828f7882d695232e86ff40'),
    'atarist': ('Atari-ST.png', '177fbadf5cfb96e097b05980e65798c264d75394d79b57ce07df9f177f1ee90d'),
    'x68': ('X68000.png', '8d0991499f7066e854d6a98a5a2db9efca616407bba1f4dd8de0a41b5c93333d'),
    'msx': ('MSX.png', 'a64a00e6079f07e956526626d8372d3094c53ba3e563f2db1be81b92193a2eb1'),
    'msx2': ('MSX2.png', 'eddd61317df066bdb56ddb3a5ffc7ea5138093425b065562e9eac0cbc4862c8b'),
    'msx2plus': ('MSX2+.png', '08282a3056ba88b02dde1dac70c9f98d50af1a9f97c0351e96084a5fabbabaf3'),
    'zxs': ('ZX-Spectrum.png', '1e2c2ef77a25f36a81e6bf7bcd6e6c9b5cdeb1ab5e37a26a0c56077321d68790'),
    'cpc': ('Amstrad-CPC.png', 'a4138129107a9644e528ad961ad73aa4003193f49c02e6f7f203c081ecbee5d0'),
    'scummvm': ('ScummVM.png', '6895f7e67ef9ba4a1cf9d3f9a5827b39b68a32156f4e84581c02f1d2d13746f0'),
    'gnw': ('Game-and-Watch.png', '5bc04c34250bae3e5d9e6072b07a36b0a8e46952881c6afddf6cba86dd30c323'),
}
