# People and Sharing (Stage 3)

**Status:** Built on `epic/stage3`. Needs a trial on a Mac (see "Not yet proven").
**Goal:** find photos of a person quickly and get them to that person.

## Decisions

| # | Decision | Why |
|---|---|---|
| AD-10 | YuNet + SFace through OpenCV, behind `FaceProvider` | Apple's Vision finds faces but has no public way to tell who someone is. Both models are small, free and run on any platform. |
| AD-11 | Models are downloaded once, only after the user agrees | Keeps the promise of no network use otherwise. Files are checked against a SHA-256. |
| AD-12 | Strict grouping; doubtful matches become questions | A stranger's photo sent to the wrong person is worse than a question too many. |
| AD-13 | Names and corrections are stored per face, and always win | Groups without a name may be rebuilt; anything the user said never is. |
| AD-14 | Only copies leave the app | The copy has the date taken and nothing else. Originals stay read-only. |
| AD-15 | Sharing runs in a short-lived helper process | AirDrop, Messages and Mail need a Mac event loop, and the app's window already lives in another process. |
| AD-16 | Large libraries place new faces first and sort everything again only after 5% growth | 500 new faces among a million take seconds instead of hours. |

## Tables

`person` (name is NULL until named; hidden = set aside) · `face` (box as fractions of the upright photo; `sure` = the user said so) · `face_vector` · `not_person` (refused pairs) · `shared_photo` (who was sent what) · `photo_copy` (exact copies of a photo) · `photo.meta_version`, `photo.faces_version` (what an older version read is read again once)

## Flow

scan or sync → `run_face_pass` (only photos that are new or changed, saved in batches) → `run_grouping` → People page asks → names and corrections → Share → `shared_photo`

## Fixed along the way

- Photos from phones held upright had sideways thumbnails, prints and faces.
- HEIC photos had no date, place or camera.
- An edited photo appeared twice and lost its tags; a photo that went missing and came back lost its favorite.
- Exact copies were never reported and swapped places at every sync.
- Choosing a folder again could skip every photo; an interrupted scan did not resume at launch.
- Unplugging the drive while the app was open was not noticed.
- Scans slowed down with library size (no index on `photo.path`), and every photo with a location started extra processes.
- Secondary buttons and filters were solid orange instead of the quiet styles in doc 13.
- The photo viewer cropped tall photos.
- The Favorites filter did nothing.

The library itself moved to the Mac afterwards: see doc 16.

## Not yet proven

AirDrop, Messages, Mail, the clipboard, and the folder window on a real Mac; scan speed from a real external drive; the same child at different ages.
