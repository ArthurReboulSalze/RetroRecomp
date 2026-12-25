## Windows in Chinese, Japanese or Korean: Mega Drive games convert again (1.15.7)

On a Windows whose system language is Chinese, Japanese or Korean, every Mega Drive conversion of 1.15.6 stopped with « can only concatenate str
(not "NoneType") to str » (issue 35). They convert again.

- **Why:** the converter read what a program writes in Windows' own code page. The reference run of the Mega Drive writes a long dash, which these
  code pages cannot read, and its whole output was lost.
- **What changes:** everything the converter reads from a program (games being checked, compilers, tools, file dialogs) is read as UTF-8, on
  every PC, and a character that cannot be read is shown as « � » instead of stopping the conversion. The other machines had the same weakness.
- **What moves:** no more than this release moves already. The games themselves are the same: nothing to convert again for it.
