# 17. Folders, events and tags (0.4.0)

What changed in stage 4, why, and what was measured. It replaces the layouts in 03 and the look in
13 and 14, and everything in the older documents about Apple's labels and the MLX search model.

## What was asked

- Move between all folders scanned earlier, and scan any of them again.
- The automatic tags are irrelevant.
- Think of an Indian family: events, travel, functions and outings are most of the photos.
- Professional, minimalist, intuitive, with subtle pastel colours.

## What other apps and studies teach

| Finding | What PiqShelf does |
|---|---|
| People look for a photo by the event, and remember their own folders well ([Patel and others](https://core.ac.uk/download/232196108.pdf)) | Events is a main page. Folders are in the sidebar, and a folder's name becomes the event's name. |
| Parents failed to find about 39% of family photos older than a year; hardly anyone tags by hand ([Whittaker and others](https://eprints.whiterose.ac.uk/10334/1/Clough_10334.pdf)) | Tags, people and events are worked out. The user only corrects. |
| Lightroom shows every folder with its count, subfolders and whether the drive is there, and can synchronise one folder ([Adobe](https://helpx.adobe.com/lightroom/help/create-folders.html)) | The same, plus when it was checked and what was found. |
| PhotoPrism matched labels by hand, because raw ones weren't useful and too many only add noise ([PhotoPrism](https://docs.photoprism.app/developer-guide/vision/tensorflow/)) | A short, chosen list. |
| digiKam keeps its own tags apart from the user's, and can redo them without touching those ([digiKam](https://docs.digikam.org/en/maintenance_tools/maintenance_autotags.html)) | The same. A tag the user removes never comes back. |
| Google's categories are mostly events, places, food and paperwork ([Google](https://developers.google.com/photos/library/legacy/guides/apply-filters)) | The same groups, filled for Indian families. |

## Folders and scanning

- `folder` holds every folder with photos and the ones above it. `rel` ends with a slash, so "this folder
  and everything below it" is one range of an index. A trigger clears `photo.folder_id` when a photo moves;
  `FolderRepository.file_photos` fills it in again.
- `Work.scan(source, rel, mode)` scans any folder. `known_files` is compared with the listing, so only new
  or changed files are opened. Each scan is stored in `scan_run`; files that can't be read are in
  `scan_problem` with the reason.
- `JobRunner` is one queue. Finding people and looking at photos are background jobs: a scan goes before
  them, and they carry on afterwards. Every job can be paused or stopped.
- Folders are checked at launch and when their drive is connected, unless that is switched off.

## Events

`indexing/events.py`. Photos are cut into sittings (a pause of five hours ends one), and sittings are joined
when they belong together: the same evening, the days of a trip away from home, the days of a festival, a
wedding with its haldi and mehendi, or one named folder. Home is where the family was on most days of a year.
Fewer than eight photos is everyday life. The name comes from, in this order: the user, a folder that says
what happened, a festival, a function, the place.

`domain/festivals.py` has the dates from 2001 to 2035. WhatsApp removes the date from photos but leaves it in
the file name, so it is read from there.

## Tags

**Cause of the irrelevant tags.** Every one of Apple's 1,303 general labels that scored 50% was added, under
its raw name. One photo of a waterfall gets nine: outdoor, land, liquid, water, water_body, waterways,
waterfall, sky and cloudy. "faces" and "text" were added as well.

**Now.** 55 tags in seven groups (`domain/tag_catalog.py`), with Marathi names and other words people type.
SigLIP 2 (Google, Apache 2.0) compares each photo with a description of each tag. It also finds photos by
description. It runs with ONNX Runtime on any computer, so what was tested here is
what runs on the Mac. It replaces the SigLIP model that had to be downloaded by hand.

**The rule.** The model's own certainty can't be used: it is high only for plain pictures of one thing. A clear
photo of a family's dog scores 0.004. What works is how much more a photo looks like a tag than like everything
else: the average of all descriptions is taken away before comparing.

| Rule, on 4,131 labelled photos | Right tags found at 90% precision |
|---|---|
| likeness as it is | 600 |
| compared with the best general description | 702 |
| average of all descriptions taken away | **1,342** |

Each tag has its own cut-off. Measured with the finished rule:

- 3,545 of 3,851 tags that could be checked were right (92%).
- 75% of everyday photos got a tag; about one tag for each photo.
- Found: Holi 95%, Christmas 91%, Ganpati 74%, food 83%, dogs 99%, beach 42%.
- Wedding, haldi, mehendi, engagement, munj, baarsa, dohale jevan, puja and four festivals: one tag on 2,941
  photos that should have none, and that one was a real bride.

Cut-offs fitted on one half of the photos were about 90% right on the other half. Some were then moved by
looking at photos close to the line, so the 92% above is not an independent test.

**Not measured:** how many real photos of weddings, haldi, mehendi, munj, baarsa and the like are found. No
labelled photos of these could be had. Their cut-offs only make sure that other photos stay out.

**Look-alikes.** Haldi looks like Holi, and Navratri like Ganpati. Only the better fit is kept (`unlike`), and
festivals need more outside their own days and less within them (`season`).

**Doubtful photos** go to `tag_maybe`, and the tag's page asks about them. An answer is never overruled.

**Descriptions in Marathi.** The model follows Marathi badly: "पावसात छत्री" (umbrella in the rain) gave plates of
food. Of the first 20 photos found, or of as many as there are:

| | English | Marathi as it is | Marathi through the word list |
|---|---|---|---|
| 30 descriptions the list was written with | 73% right | 25% | 72% |
| 30 new descriptions | 58% | 21% | 53%, and 59% after adding six missing words |

`domain/marathi_words.py` has about 900 words for what family photos show, and `search/marathi.py` turns a
description into simple English. Words it doesn't know are still given to the model in Marathi. A ready-made
translation model (opus-mt-mul-en, 118 MB) was tried and made nonsense of these phrases.

A scene named inside a description ("children at the beach") is not used as a tag as well, because that would hide
every photo the tag missed. Festivals and functions are, because they go by the date too.

**Sizes of the model files.** The half-size picture part gives the same results as the full one. The quarter-size
picture part (agreement 0.55) and word part (0.94 to 0.98) are not good enough.

## The screens

- White page, so the photos are the colour. One accent, the peacock blue of a Paithani. One pastel for each photo
  folder, and pastels mean nothing else. Mukta (Ek Type, open font licence) has Marathi and English in one design.
- Photos are never cropped on the wall. It draws only what is near the window.
- No browser draws anything taller than about 33 million pixels. A taller wall is shown in parts (`shift` in
  `photo_wall.js`).

## Speed with a million photos

On a small test machine with two cores. 837,603 of them were on connected drives.

| | |
|---|---|
| First start after the update, once | 20 s |
| All photos, in months | 0.6 s |
| A folder with 656,473 photos, in the window | 1 s |
| Jump to another year | 0.2 s |
| Find all events (2,734) | 17 s |

## Not tried on a Mac

Apple's engine for the picture model (it is tried once in a process of its own, and used only if it is faster and
agrees), the folder window, real drives, "Show in Finder", and how long a million photos take.
