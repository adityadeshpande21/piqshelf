"""The tags PiqShelf looks for by itself: what an Indian family searches its photos for.

Festivals, functions at home, trips and outings come first, because those are the photos
people take and look for. An image model can name thousands of other things ("liquid",
"structure", "people"), but almost none of them help anyone find a photo, so the app only ever
asks about the ones below. Each has a Marathi name, other words someone may type for it, and a
few phrases that describe it to the model.
"""

from __future__ import annotations

from dataclasses import dataclass

# How much more a photo has to look like a tag than like everything else before PiqShelf adds
# the tag. The model's own certainty is no use here: it is only high for plain pictures of one
# thing, and a family photo never is. Every number below was measured; see
# piqshelf-files/17-folders-events-and-tags.md.
SURE = 0.09  # for tags the user adds
FEWER, MORE = 0.02, -0.015  # what "only when sure" and "more photos" add to a tag's own number
ASK = 0.015  # the user is asked about photos that come this close
# For festivals, when the date of the photo is known. Tags that already need little get no help.
IN_SEASON, NO_HELP_BELOW, OUT_OF_SEASON = -0.02, 0.075, 0.03

# Together with the phrases of all tags, this is the "everything else".
BACKGROUND = (
    "a photo", "a photo of a person", "a photo of people", "a man", "a woman", "a child", "a street",
    "a room in a house", "a building", "grass and trees", "the sky", "a wall", "an object on a table",
    "a face close up", "people standing outdoors", "people sitting indoors", "text", "a picture of something",
    "a family at home", "clothes", "a shop", "water", "a road", "an office", "a crowd",
)


@dataclass(frozen=True)
class CatalogTag:
    name: str
    marathi: str
    group: str
    phrases: tuple[str, ...]
    also: tuple[str, ...] = ()
    cut: float = SURE
    season: str | None = None  # the festival of domain.festivals it belongs to
    unlike: tuple[str, ...] = ()  # tags that look similar: only the better fit is kept


FESTIVALS, FUNCTIONS, TRIPS, PEOPLE, FOOD, EVERYDAY, CLUTTER = GROUPS = (
    "Festivals",
    "Family functions",
    "Trips and outings",
    "People",
    "Food",
    "Everyday",
    "Paperwork and phone",
)

T = CatalogTag
CATALOG: tuple[CatalogTag, ...] = (
    T("Diwali", "दिवाळी", FESTIVALS, ("Diwali oil lamps", "a family celebrating Diwali with diyas", "a Diwali lantern"), ("deepavali", "diya", "akash kandil", "दिवा", "भाऊबीज", "bhaubeej"), season="Diwali", cut=0.105),
    T("Ganeshotsav", "गणेशोत्सव", FESTIVALS, ("a Ganesh idol", "a decorated Ganpati at home", "a Ganpati visarjan procession"), ("ganpati", "ganesh", "ganesh chaturthi", "visarjan", "गणपती", "विसर्जन"), season="Ganeshotsav", cut=0.083),
    T("Holi", "होळी", FESTIVALS, ("people covered in coloured powder at Holi",), ("rang panchami", "dhulivandan", "रंगपंचमी", "धुळवड"), season="Holi", cut=0.071),
    T("Navratri and garba", "नवरात्र", FESTIVALS, ("women in chaniya choli dancing garba with dandiya sticks", "a Durga idol"), ("navratri", "garba", "dandiya", "durga", "dasara", "दसरा", "गरबा"), season="Navratri", cut=0.105, unlike=("Ganeshotsav",)),
    T("Gudi Padwa", "गुढीपाडवा", FESTIVALS, ("a gudi hoisted outside a house for Gudi Padwa",), ("padwa", "गुढी"), season="Gudi Padwa", cut=0.105),
    T("Kite flying", "पतंग", FESTIVALS, ("people flying kites on a rooftop",), ("sankranti", "makar sankranti", "kite", "मकर संक्रांत"), season="Makar Sankranti", cut=0.074),
    T("Dahi Handi", "दहीहंडी", FESTIVALS, ("a human pyramid breaking a dahi handi pot",), ("gokulashtami", "janmashtami", "गोकुळाष्टमी"), season="Dahi Handi", cut=0.125),
    T("Raksha Bandhan", "रक्षाबंधन", FESTIVALS, ("a sister tying a rakhi on her brother's wrist",), ("rakhi", "राखी"), season="Raksha Bandhan", cut=0.105),
    T("Christmas", "नाताळ", FESTIVALS, ("a Christmas tree", "people in Santa hats at Christmas"), ("xmas",), season="Christmas", cut=0.067),
    T("Fireworks", "फटाके", FESTIVALS, ("fireworks in the night sky", "a child holding a burning sparkler"), ("crackers", "phatake", "fuljhadi"), cut=0.075),
    T("Rangoli", "रांगोळी", FESTIVALS, ("a rangoli pattern on the floor",), ("kolam",), cut=0.09),
    T("Wedding", "लग्न", FUNCTIONS, ("an Indian bride and groom at their wedding", "a Hindu wedding ceremony in a mandap", "a wedding reception with the couple on a stage"), ("marriage", "lagna", "vivah", "shaadi", "reception", "विवाह", "रिसेप्शन"), cut=0.09, unlike=("Ganeshotsav",)),
    T("Haldi", "हळद", FUNCTIONS, ("a haldi ceremony with turmeric on the face",), ("halad", "turmeric"), cut=0.12, unlike=("Holi",)),
    T("Mehendi", "मेहंदी", FUNCTIONS, ("hands with henna mehndi patterns",), ("mehndi", "henna"), cut=0.08),
    T("Engagement", "साखरपुडा", FUNCTIONS, ("a couple exchanging rings at an Indian engagement ceremony",), ("sakharpuda", "ring ceremony"), cut=0.09),
    T("Munj", "मुंज", FUNCTIONS, ("an upanayana thread ceremony for a boy", "a young boy with a shaved head in a dhoti at a Hindu thread ceremony"), ("upanayan", "thread ceremony", "vratabandh", "व्रतबंध"), cut=0.11, unlike=("Puja",)),
    T("Baarsa", "बारसे", FUNCTIONS, ("a baby naming ceremony with a decorated cradle",), ("barsa", "naming ceremony", "namkaran", "cradle", "पाळणा"), cut=0.105),
    T("Dohale Jevan", "डोहाळे जेवण", FUNCTIONS, ("a pregnant woman at an Indian baby shower with flower jewellery",), ("baby shower", "godh bharai"), cut=0.1),
    T("Birthday", "वाढदिवस", FUNCTIONS, ("a birthday party with a cake", "blowing out birthday candles", "a room decorated with birthday balloons"), ("bday", "cake cutting", "balloons"), cut=0.1),
    T("Puja", "पूजा", FUNCTIONS, ("a Hindu puja ceremony at home", "a priest performing a havan", "a family sitting for a Satyanarayan puja"), ("pooja", "havan", "satyanarayan", "aarti", "आरती", "सत्यनारायण"), cut=0.1),
    T("On stage", "कार्यक्रम", FUNCTIONS, ("children performing on a school stage", "a dance performance on a stage", "a musician performing at a concert"), ("gathering", "annual day", "concert", "performance", "स्नेहसंमेलन"), cut=0.1),
    T("Graduation", "पदवीदान", FUNCTIONS, ("a graduate in cap and gown",), ("convocation", "degree"), cut=0.12),
    T("Dancing", "नाच", FUNCTIONS, ("people dancing at a party", "a baraat procession with people dancing"), ("dance", "sangeet", "baraat", "नृत्य", "वरात"), cut=0.105),
    T("Beach", "समुद्रकिनारा", TRIPS, ("a beach", "a family at the beach"), ("sea", "konkan", "समुद्र"), cut=0.08),
    T("Hills", "डोंगर", TRIPS, ("green hills in the monsoon", "a mountain landscape", "a view from a hill station"), ("mountains", "hill station", "ghat", "sahyadri", "घाट"), cut=0.065),
    T("Waterfall", "धबधबा", TRIPS, ("a waterfall",), ("dhabdhaba",), cut=0.088),
    T("Lake or river", "नदी आणि तलाव", TRIPS, ("a lake", "a river", "a river ghat with steps"), ("lake", "river", "dam", "नदी", "तलाव", "धरण"), cut=0.065),
    T("Snow", "बर्फ", TRIPS, ("snow", "people playing in the snow"), ("manali", "kashmir"), cut=0.089),
    T("Temple", "मंदिर", TRIPS, ("a Hindu temple", "the carved tower of an Indian temple"), ("mandir", "devdarshan", "darshan", "देऊळ", "देवदर्शन"), cut=0.09, unlike=("Ganeshotsav",)),
    T("Fort or monument", "किल्ला", TRIPS, ("an old Indian fort", "an Indian palace", "a historic monument"), ("fort", "palace", "monument", "killa", "gad", "गड", "राजवाडा"), cut=0.096),
    T("Trek", "ट्रेक", TRIPS, ("people trekking on a hill with backpacks",), ("hike", "hiking", "trekking"), cut=0.08),
    T("Picnic", "सहल", TRIPS, ("a family picnic on the grass", "a group eating outdoors on a day trip"), ("sahal", "outing", "farmhouse"), cut=0.098),
    T("Pool or water park", "पोहणे", TRIPS, ("people in a swimming pool", "a water slide at a water park"), ("swimming", "swimming pool", "water park", "resort"), cut=0.09),
    T("Zoo or safari", "वन्यप्राणी", TRIPS, ("a wild animal such as an elephant, tiger or deer", "an animal in a zoo enclosure"), ("elephant", "tiger", "jungle safari", "हत्ती", "वाघ"), cut=0.115),
    T("Boat ride", "बोट", TRIPS, ("people riding in a boat", "a boat on the water"), ("boat", "ferry", "houseboat"), cut=0.088),
    T("Train", "आगगाडी", TRIPS, ("an Indian train", "inside a train compartment"), ("railway", "station", "रेल्वे"), cut=0.092),
    T("Flight", "विमान", TRIPS, ("an aeroplane", "the view from an aeroplane window", "inside an airport terminal"), ("airplane", "aeroplane", "airport", "plane", "विमानतळ"), cut=0.105),
    T("Sunset", "सूर्यास्त", TRIPS, ("a sunset", "the sun low over the horizon"), ("sunrise", "सूर्योदय"), cut=0.084),
    T("City by night", "रात्रीचे शहर", TRIPS, ("a city street at night with lights", "a city skyline at night"), ("night", "lights"), cut=0.11),
    T("Garden", "बाग", TRIPS, ("a garden full of flowers", "a park with a lawn and trees"), ("park", "बगीचा", "उद्यान"), cut=0.06),
    T("Baby", "बाळ", PEOPLE, ("a baby", "a newborn baby"), ("newborn", "infant", "toddler"), cut=0.09),
    T("Group photo", "ग्रुप फोटो", PEOPLE, ("a posed group photo of a large family", "a posed group photo of many people"), ("family photo", "सहकुटुंब"), cut=0.05),
    T("Children playing", "खेळणारी मुले", PEOPLE, ("children playing outside", "a child on a playground slide or swing"), ("playground", "kids", "swing", "झोका"), cut=0.066),
    T("Meal", "जेवण", FOOD, ("an Indian thali", "a plate of food", "a family eating together at a table"), ("food", "thali", "lunch", "dinner", "restaurant", "थाळी", "पंगत"), cut=0.035),
    T("Sweets and cake", "मिठाई", FOOD, ("Indian sweets on a plate", "a decorated cake"), ("cake", "mithai", "dessert", "modak", "केक", "मोदक"), cut=0.115),
    T("Street food", "चाट", FOOD, ("Indian street food such as pani puri, vada pav or samosa",), ("chaat", "vada pav", "pani puri", "वडापाव", "पाणीपुरी"), cut=0.055),
    T("Flowers", "फुले", EVERYDAY, ("a close-up of flowers",), ("phool",), cut=0.055),
    T("Dog", "कुत्रा", EVERYDAY, ("a dog",), ("puppy",), cut=0.045),
    T("Cat", "मांजर", EVERYDAY, ("a cat",), ("kitten",), cut=0.11),
    T("Birds", "पक्षी", EVERYDAY, ("a bird",), ("bird", "peacock", "मोर"), cut=0.085),
    T("Car", "गाडी", EVERYDAY, ("a car", "a family with their new car"), ("new car", "cars"), cut=0.075),
    T("Two-wheeler", "दुचाकी", EVERYDAY, ("a motorcycle", "a scooter", "a bicycle"), ("motorcycle", "scooter", "bike", "bicycle", "cycle", "सायकल", "बाईक"), cut=0.078),
    T("Cricket", "क्रिकेट", EVERYDAY, ("people playing cricket",), ("match",), cut=0.115),
    T("Documents", "कागदपत्रे", CLUTTER, ("a photo of a printed document", "a page of handwritten notes", "an Indian identity card such as Aadhaar or PAN"), ("papers", "aadhaar", "pan card", "passport", "certificate", "आधार"), cut=0.09, unlike=("Greetings and forwards",)),
    T("Bills", "पावत्या", CLUTTER, ("a shop receipt", "an invoice"), ("receipt", "invoice", "बिल"), cut=0.09),
    T("Screenshots", "स्क्रीनशॉट", CLUTTER, ("a screenshot of a phone screen", "a screenshot of an app"), ("screenshot",), cut=0.1, unlike=("Greetings and forwards", "Documents")),
    T("Greetings and forwards", "शुभेच्छा संदेश", CLUTTER, ("a greeting card with text", "a good morning message with a quote", "a festival greeting poster with text"), ("good morning", "whatsapp forward", "meme", "शुभ सकाळ"), cut=0.1),
)
