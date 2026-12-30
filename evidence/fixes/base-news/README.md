# Is there a newer Bazzite? (E-549)

2026-12-23. Level: UNIT, and the registry's own answers. Nothing here was booted.

Most repairs of the kernel, of Mesa and of KDE reach TGOS with a new Bazzite image. `lab/bases.sh` pins one image for each edition, so somebody has to notice that a newer one is there. Until now that was a look at Bazzite's web
page. `tools/base-news.py` asks the registry instead. It takes 3 seconds, keeps nothing and changes nothing:

```
$ python3 -I tools/base-news.py
desktop: TGOS is built on Bazzite 45.20261221 (kernel 7.3.9-ogc1.1.fc45.x86_64, 1 day old), which is `stable` today
  Bazzite's `testing` (testing-45.20261219.1) has kernel 7.3.9-ogc2.1.fc45.x86_64
nvidia: TGOS is built on Bazzite 45.20261221 (kernel 7.3.9-ogc1.1.fc45.x86_64, 1 day old), which is `stable` today
  Bazzite's `testing` (testing-45.20261219.1) has kernel 7.3.9-ogc2.1.fc45.x86_64
```

Exit code 0 says that the pinned images are the newest, 1 that there is a newer one, 2 that something went wrong before the answer was whole. An older image under `stable` also gives 1: Bazzite may have taken a version back, and that needs a look too. Since 2026-12-30 one case of that gives 0: a pinned base whose version begins with `testing-` is ahead of `stable` by intent ([D-619](../../../docs/decisions.md#d-619)), and the program says so instead. The day `stable` names a newer image than that base it says NEWER as before.

With the kernel project's CVE records (`--records`) it also counts the published flaws that the newer kernel repairs. With the pins of 0.1.9 it said on the same day, in 6 seconds:

```
desktop: TGOS is built on Bazzite 45.20261207 (kernel 7.3.6-ogc4.1.fc45.x86_64, 15 days old). NEWER: 45.20261221 (kernel 7.3.9-ogc1.1.fc45.x86_64, 1 day old), sha256:f4657136464032661431b24559223ad54e7a1f5181ab5c8718eae0a55259f94c
  its kernel repairs 1115 published flaws: 635 in the group "programs", 129 in the group "devices that somebody plugs in, and radios", 351 in the group "other drivers"
  Bazzite's `testing` (testing-45.20261219.1) has kernel 7.3.9-ogc2.1.fc45.x86_64
nvidia: TGOS is built on Bazzite 45.20261207 (kernel 7.3.6-ogc4.1.fc45.x86_64, 15 days old). NEWER: 45.20261221 (kernel 7.3.9-ogc1.1.fc45.x86_64, 1 day old), sha256:04f56e1b3dea820a3d93a9c7f592b706a4f8ad8d0a41c1fab4888ab282c15746
  its kernel repairs 1115 published flaws: 635 in the group "programs", 129 in the group "devices that somebody plugs in, and radios", 351 in the group "other drivers"
  Bazzite's `testing` (testing-45.20261219.1) has kernel 7.3.9-ogc2.1.fc45.x86_64
exit 1
```

1,115 is the number of E-541 for these two kernels; both tools read the records by the same rules (`tools/kernel-flaws.py`). The count knows no configuration: about one in five of the flaws that 7.3.9 still has is in a file that Bazzite's kernel leaves out (E-541). `tools/kernel-flaws.py` tells
them apart, for an unpacked base.

## What it does not say

- The version, the date and the kernel are Bazzite's own labels. The build checks the signature of an image, this tool does not.
- Whether the newer base is better. [Changing the base](../../../docs/build-and-test.md#changing-the-base) says how to find that out.
- A new kernel is not the only reason for a new image. For the other packages the comparison of the two bases (`lab/compare-bases/compare.sh`) is the way.
- While the pinned base is a build of Bazzite's `testing` branch: that `testing` has a newer build, or that `stable` went back to an image older than the base. The tool compares the pinned base with `stable` only, so both give exit code 0, and the daily check opens no issue and
  writes no comment. It still prints the image that `stable` names, and the build that `testing` names when its kernel is another than `stable`'s ([KI-776](../../../docs/known-issues.md)).
