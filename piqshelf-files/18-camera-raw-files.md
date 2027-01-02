# 18. Camera RAW files (0.4.1)

Until 0.4.0 the scanner knew only JPEG, PNG, HEIC, TIFF and WebP. RAW files were skipped, and nothing said so.

## How they are read

`system/raw.py`, with LibRaw (through rawpy). A camera saves an ordinary JPEG inside each RAW file. That JPEG is
used for the wall, the viewer, faces, tags and sharing wherever it is large enough: it has the colours people know
and opens in 0.1 to 0.2 seconds. If it is too small, as for a print from a Sony file, the photo is developed from
the RAW data and given the shape and colours of the JPEG, so a print looks like the screen.

LibRaw 0.22 can't unpack the newest phone files yet (ProRAW and Samsung files with JPEG XL inside). For those, the
largest JPEG in the file is used, which is full size in a Samsung file and 12 megapixels in an iPhone one.

Date, place and camera come from the file's own tables: the CMT boxes of a CR3, the TIFF tables of most others, and
the JPEG for Fujifilm and Panasonic.

## RAW and JPEG of one shot

They are one photo, in any folders, if the name, the second it was taken and the camera agree
(`PhotoRepository.other_format_of`). The JPEG is shown and the RAW file is kept as its copy in `photo_copy`. If the
JPEG goes, the RAW file takes over with the same tags, albums and favourite. A JPEG exported later under the same
name takes the place of the RAW photo. A name alone isn't enough: phones and cameras both start at IMG_0001.

## Tried with

Twelve real files: Canon 30D, 70D and G12, Nikon D80 and D700, Sony a6300 and a7 II, Fujifilm X100V, Panasonic GH4,
Ricoh GR III, iPhone 15 Pro and Galaxy S24.

CR3: details were read from a real EOS R6 file whose pictures had been cut out. A full-size JPEG was put back where
that file says it belongs, and LibRaw opened it. **A whole CR3 straight from a camera has not been tried.**
