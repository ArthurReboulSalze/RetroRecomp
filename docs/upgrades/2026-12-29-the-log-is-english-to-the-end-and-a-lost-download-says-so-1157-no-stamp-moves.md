## The log is English to the end, and a lost download says so (1.15.7, no stamp moves)

- **A lost connection says so.** A first conversion fetches its engine's sources with Git. When the network dropped, the log said « Commande interrompue (128). », then everything Git had written, progress figures included. It now says « The download stopped (network). Start the conversion again: it continues by itself. », then Git's own words. A full disk, a refused certificate or an address that no longer exists is not called a network problem.
- **The other French sentences are gone from the log.** A game that failed was written as « title : reason », and the reason stayed in French there. Every sentence of the build modules now has its English, alone or after a game's name. The queue and the summary of a reconversion say the reason in your language where it has one, in English otherwise.
- **The command line announces the shared base.** A first `batch` downloads all of it, over 400 MB, and said nothing until it was there. It now says the size first, then how far it is.
- **What moves:** no stamp.
