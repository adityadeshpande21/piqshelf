"""Marathi words for what photos show, with the English the picture model knows them by.

The model finds photos by an English description far better than by a Marathi one. Words are
written as the part that stays the same when endings are added (घोडा, घोड्यावर: घोड). A star marks
a word that describes the next one (लाल शर्ट: red shirt). Common Hindi words are at the end.
"""

from __future__ import annotations

_WORDS = """
आई=mother; बाबा/वडील/वडिल=father; आजी=grandmother; आजोबा=grandfather; आजीआजोबा=grandparents; बहीण/बहिण=sister; भाऊ/भावा=brother
ताई=young woman; दादा=young man; काका/मामा=man; काकू/काकी/मामी/मावशी/आत्या=woman; नवरा/नवरदेव=groom; नवरी/वधू/नवऱ्या मुली=bride
नवरा नवरी/नवरानवरी/वधूवर=bride and groom; बायको=wife; जोडप=couple; मुलगा/मुलाच=boy; मुलगी/मुलीच=girl; मुलगे=boys; मुली=girls
मुले/मुलं/मुलां/पोरं/पोरे/लेकरं=children; मूल/मुल=child; बाळ/तान्ह=baby; नातवंड/नातू/नात=grandchild; माणूस/माणस/पुरुष=man; माणसे/माणसं/माणसां/लोक=people
बाई/बाय/स्त्री/महिला=woman; बायका/महिलां/स्त्रिय=women; कुटुंब/परिवार=family; मित्र/मैत्रिण/मैत्रीण/मैत्रिणी=friends; पाहुण=guests
गर्दी=crowd; गट/ग्रुप=group; शिक्षक/शिक्षिका=teacher; विद्यार्थ=students; भटजी/गुरुजी/पुजारी=hindu priest; शेतकरी/शेतकऱ्य=farmer; पोलीस/पोलिस=policeman
सैनिक=soldier; डॉक्टर=doctor; दुकानदार=shopkeeper; म्हातार=*old; तरुण=*young; वारकरी/वारकऱ्य=pilgrims walking; नेता=man giving a speech
चेहरा/चेहऱ्य=face; डोळ=eyes; हात=hand; पाय=feet; केस=hair; दाढी=beard; मिशी/मिशा=moustache; दात=teeth; ओठ=lips; पाठ=back
हसणार/हसत/हसर=*smiling; रडणार/रडत=*crying; झोपलेल/झोपणार/झोपत=sleeping; बसलेल/बसणार=sitting; उभे/उभा/उभी/उभ्या=standing
चालणार/चालत=walking; धावणार/धावत/पळणार/पळत=running; उडी=jumping; मारणार=; मारत=; मारलेल=; उडणार/उडत=flying; पोहणार/पोहत/पोहण=swimming
खेळणार/खेळत=playing; नाचणार/नाचत/नाच/नृत्य=dancing; गाणार/गात/गाण=singing; वाजवणार/वाजवत=playing; वाचणार/वाचत=reading; लिहिणार/लिहित=writing
खाणार/खात/जेवणार/जेवत=eating; पिणार/पित=drinking; चढणार/चढत/चढलेल=climbing; उतरणार/उतरत=going down; चालवणार/चालवत=riding; बघणार/बघत/पाहणार/पाहत=looking
पकडणार/पकडत/पकडलेल/धरलेल=holding; घातलेल/घालून/नेसलेल/नेसून=wearing; लावलेल/लावणार/लावत=; बांधलेल/बांधणार=wearing; कापणार/कापत/कापण=cutting
उडवणार/उडवत=flying; फोडणार/फोडत=; बनवणार/बनवत/करणार/करत=making; शिजवणार/स्वयंपाक=cooking; विकणार/विकत=selling; देणार/देत=giving; घेणार/घेत/घेतलेल/घेऊन=holding
ओवाळण/ओवाळणार/ओवाळत/औक्षण=woman holding an aarti plate with lamp; झोका/झोक/झोपाळ=swing; घसरगुंडी/घसरगुंड=playground slide; कडेवर=carrying a child; मिठी=hugging
हळद खेळ=; स्वार=riding; बसून=sitting; झोपून=lying down; भिजणार/भिजत/भिजलेल=*wet; काढणार/काढत/काढलेल=making; सजवलेल/सजलेल=*decorated; भाषण=giving a speech
लाल/तांबड=*red; पिवळ=*yellow; निळ=*blue; हिरव=*green; पांढर=*white; काळ=*black; गुलाबी=*pink; केशरी/भगव=*orange; जांभळ=*purple; सोनेरी=*golden; तपकिरी=*brown; रंगीत/रंगीबेरंगी=*colourful
मोठ=*big; लहान/छोट=*small; उंच=*tall; जुन=*old; नवीन/नव्या=*new; सुंदर=*beautiful; भरपूर/खूप=*many; दोन=*two; तीन=*three; एक/एका=*one; चार=*four; पाच=*five
साडी/साड्या=saree; नऊवारी=nauvari saree; पैठणी=silk saree; शर्ट/सदर=shirt; कुर्ता/कुर्त=kurta; धोतर=dhoti; सोवळ=silk dhoti; फेटा/फेट/पगडी=turban; टोपी/टोप्य=hat; चष्मा/चष्म=glasses
गॉगल=sunglasses; कपड=clothes; ड्रेस/फ्रॉक=dress; लेहंगा/घागरा=lehenga; शेरवानी=sherwani; सूट=suit; गणवेश=school uniform; स्वेटर=sweater; जॅकेट=jacket; रेनकोट=raincoat; बूट/चप्पल=shoes
दागिन=gold jewellery; नथ=nose ring; बांगड=bangles; मंगळसूत्र=gold necklace; हार/माळ/पुष्पहार=flower garland; गजर=flowers in hair; मुंडावळ=wedding headdress; कुंकू/टिळा/टिकली=forehead mark; मुकुट=crown
मुखवट/मास्क=mask; बॅग/पिशवी/पिशव्य=bag; दप्तर=school bag; घड्याळ=watch; छत्री/छत्र्य=umbrella; मोबाईल/फोन=mobile phone; कॅमेरा/कॅमेऱ्य=camera; लॅपटॉप=laptop; संगणक=computer; टीव्ही=television
पुस्तक=book; वही=notebook; पेन=pen; चित्र=drawing; फळा/फळ्या=blackboard; खेळणी/खेळण्य=toys; बाहुली/बाहुल्य=doll; फुगा/फुग=balloons; भेटवस्तू/भेट=gift; खुर्ची/खुर्च्य=chair; टेबल=table
पलंग/खाट=bed; सोफा/सोफ्य=sofa; पाळणा/पाळण=cradle; दरवाज/दार=door; खिडक=window; भिंत=wall; जिना/जिन्य/पायऱ्य/पायरी=stairs; गच्ची/गॅलरी/बाल्कनी=balcony; अंगण=courtyard; छप्पर=roof
घर=house; वाडा/वाड्य=old house; इमारत=building; खोली/खोल्य=room; स्वयंपाकघर=kitchen; शाळा/शाळे=school; कॉलेज/महाविद्यालय=college; ऑफिस/कार्यालय=office; हॉटेल=restaurant; दुकान=shop
बाजार/मंडई=market; मॉल=shopping mall; दवाखान/रुग्णालय=hospital; सभागृह/हॉल=hall; मंडप=wedding tent; स्टेज/रंगमंच/व्यासपीठ=stage; नाटक=play on a stage; सिनेमा=cinema; संग्रहालय=museum
गाव/खेडेगाव=village; शहर=city; रस्ता/रस्त=street; चौक=crossroads; पूल/पुल=bridge; घाट=winding mountain road; किल्ला/किल्ल/गड=fort; राजवाड/महाल=palace; मंदिर/देऊळ/देवळ=temple; मशीद=mosque; चर्च=church
लेणी/लेण्य/गुहा=cave; पुतळ=statue; मूर्ती=idol; कारंज=fountain; बाग/बगीच/उद्यान=garden; मैदान=playground; शेत=farm field; जंगल/अरण्य=forest; धरण=dam; विहीर/विहिर=well
समुद्रकिनार/समुद्रकाठ/किनार=beach; समुद्र=sea; लाट/लाटा=waves; वाळू/वाळूच=sand; नदी/नद्य=river; तलाव/तळ्य/तळ=lake; धबधब=waterfall; पाणी/पाण=water; डोंगर/पर्वत/टेकडी=mountain; दरी/दऱ्य=valley
बर्फ=snow; पाऊस/पावस=rain; ढग=clouds; धुक=fog; आकाश/आभाळ=sky; सूर्यास्त=sunset; सूर्योदय=sunrise; सूर्य/ऊन/उन्ह=sun; चंद्र=moon; चांदण/तार=stars; इंद्रधनुष्य=rainbow; वीज=lightning
रात्र=night; सकाळ=morning; संध्याकाळ=evening; दुपार=daytime; उन्हाळ=summer; हिवाळ=winter; पावसाळ=monsoon rain; अंधार=dark; दिवस=daytime
झाड/वृक्ष=tree; पान=leaves; फूल/फुल=flowers; गुलाब=rose; कमळ=lotus; झेंडू=marigold flowers; सूर्यफूल/सूर्यफुल=sunflower; मोगर=jasmine flowers; गवत=grass; रोप/कुंडी/कुंड्य=plant in a pot; तुळस/तुळशी=tulsi plant; नारळ=coconut; दगड/खडक=rocks; माती=soil
कुत्र=dog; पिल्ल=puppy; मांजर=cat; गाय/गाई=cow; वासरू=calf; बैल=bull; म्हैस/म्हशी=buffalo; शेळी/बकरी/बकर=goat; मेंढ=sheep; घोड=horse; उंट=camel; हत्ती=elephant; माकड/वानर=monkey; वाघ=tiger; सिंह=lion
हरीण/हरण=deer; अस्वल=bear; बिबट=leopard; ससा/सस=rabbit; साप=snake; मासा/मास=fish; कासव=turtle; मगर=crocodile; पक्षी/पक्ष्य=bird; मोर=peacock; पोपट=parrot; कबूतर=pigeon; कावळ=crow; बदक=duck; कोंबड=chicken; फुलपाखर=butterfly; मधमाश=bee; प्राणी/प्राण्य=animals
गाडी/गाड्य/कार=car; सायकल=bicycle; मोटरसायकल/मोटारसायकल/दुचाकी/बाईक=motorcycle; स्कूटर=scooter; रिक्षा/रिक्ष=auto rickshaw; बस=bus; ट्रक=truck; ट्रॅक्टर=tractor; बैलगाडी=bullock cart; घोडागाडी/टांगा=horse carriage
रेल्वे/आगगाडी/ट्रेन=train; स्टेशन/स्थानक=railway station; विमान=airplane; विमानतळ=airport; हेलिकॉप्टर=helicopter; बोट/होडी/नाव=boat; जहाज=ship; रोपवे=cable car; प्रवास=travelling; सहल=picnic; तंबू=camping tent; शेकोटी=campfire
क्रिकेट=cricket; फुटबॉल=football; बॅडमिंटन=badminton; बास्केटबॉल=basketball; टेनिस=tennis; हॉकी=hockey; कबड्डी=kabaddi; कुस्ती=wrestling; योग/योगासन=yoga; व्यायाम=exercise; शर्यत=race; बुद्धिबळ=chess; पत्ते=playing cards; कॅरम=carrom board
चेंडू/बॉल=ball; बॅट=bat; पतंग=kites; ट्रॅम्पोलिन=trampoline; स्केटिंग=skating; पोहण्याचा तलाव/स्विमिंग पूल/जलतरण=swimming pool; वॉटर पार्क=water park; जत्रा/जत्रे=fair; आकाशपाळण=ferris wheel; सर्कस=circus; जादू=magician; बक्षीस/बक्षिस/पारितोषिक=prize ceremony; ट्रॉफी=trophy; पदक=medal
गिटार=guitar; तबला/तबल=tabla; ढोल/ताशा/ताश=drums; हार्मोनियम/पेटी=harmonium; बासरी=flute; सितार=sitar; पियानो=piano; वाद्य=musical instrument; माईक=microphone; बँड=band of musicians; लेझीम=lezim dance with drums; भजन/कीर्तन=people singing devotional songs; गायक/गायिका=singer
लग्न/विवाह=wedding; साखरपुड=engagement ceremony; हळद/हळदी=turmeric on face; मेहंदी/मेंदी=henna on hands; मुंज=boy with shaved head in thread ceremony; बारसं/बारश=baby naming ceremony; डोहाळ=pregnant woman with flowers; वाढदिवस=birthday; केक=cake; मेणबत्त=candles; पूजा/पूजे=hindu puja; आरती=aarti with lamps; होम/हवन=fire ritual; प्रसाद=food offering; वरात=wedding procession; मिरवण=procession in the street
दिवाळी=diwali lamps; दिवा/दिवे/दिव्य/पणत=oil lamps; समई=brass lamp; आकाशकंदील/कंदील/कंदिल=lantern; रांगोळी/रांगोळ्य=rangoli; फटाक=fireworks; फुलबाज=sparklers; गणपती/गणेश/बाप्पा/बाप्प=ganesha idol; मोदक=modak sweets; होळी/रंगपंचमी/धुळवड=people covered in holi colours; रंग=colour powder; दहीहंडी/दहीहंड=human pyramid; गोविंदा=human pyramid
नवरात्र=durga idol; गरबा/दांडिया=garba dance; दसरा/दसऱ्य=dussehra; गुढी=gudhi; राखी=rakhi; नाताळ/ख्रिसमस=christmas; सांताक्लॉज/सांता=santa claus; ईद=eid; विसर्जन=idol immersion in water; देव/देवी/देवघर=hindu god; झेंडा/झेंड/ध्वज=flag; कृष्ण=krishna; शिवाजी महाराज/शिवाजी=statue of shivaji; विठ्ठल=vitthal idol; सजावट=decorations; तोरण=door garland
जेवण/जेवणा=meal; ताट/थाळी=thali plate of food; पंगत=people eating in rows on the floor; केळीच्या पान=banana leaf; नाश्ता=breakfast; वडापाव=vada pav; पावभाजी=pav bhaji; पोहे=poha; मिसळ=misal pav; भेळ=bhel puri; पाणीपुरी=pani puri; भजी=pakora; समोस=samosa; इडली=idli; डोसा/डोस=dosa; पोळी/चपाती=chapati; भाकरी=bhakri flatbread; पुरणपोळ=puran poli; भात=rice; बिर्याणी=biryani
वरण/डाळ=dal; आमटी=curry; भाजी/भाज्य=vegetables; कोशिंबीर=salad; लोणच=pickle; पापड=papad; श्रीखंड=shrikhand; लाडू=laddu; जिलेबी=jalebi; गुलाबजाम=gulab jamun; करंजी/चकली/फराळ=diwali snacks; मिठाई=indian sweets; आईस्क्रीम/आइस्क्रीम=ice cream; चॉकलेट=chocolate; पिझ्झा=pizza; बर्गर=burger; चहा=tea; कॉफी=coffee; दूध=milk; ताक=buttermilk; सरबत=juice; पेय=drink
आंब=mango; केळ=banana; सफरचंद=apple; द्राक्ष=grapes; कलिंगड=watermelon; संत्र=orange fruit; डाळिंब=pomegranate; स्ट्रॉबेरी=strawberry; फळ=fruit; कांद=onion; टोमॅटो=tomato; मिरची=chilli; मका/कणीस/कणस=corn; बटाट=potato; अंड=egg; मटण/चिकन=meat curry; भांडी/भांडे/भांड्य=cooking pots; चूल=clay stove; गॅस=gas stove
कागद=paper document; बिल/पावती=bill; पत्रिका=invitation card; ओळखपत्र=identity card; तिकीट=ticket; नकाशा=map; फलक/पाटी=sign; पोस्टर=poster; वर्तमानपत्र/पेपर=newspaper; स्क्रीन=screenshot; परीक्षा=exam; पदवी/पदवीदान=graduation; कार्यक्रम=event on a stage; स्पर्धा=competition; संमेलन/सभा=gathering; प्रदर्शन=exhibition; सेल्फी=selfie; सावली/सावल्य=shadow; प्रतिबिंब=reflection
बाक=bench; चिखल=mud; आरसा/आरस/आरश=mirror; स्केटबोर्ड=skateboard; मिटलेल/मिटून=*closed; भांडत/भांडण=fighting; पिकनिक=picnic; पार्टी=party; बोलणार/बोलत/गप्पा=talking; आंघोळ/अंघोळ=bathing; अभ्यास=studying; झाडू=broom; फुलदाणी=flower vase; दिवाणखान=living room; बाथरूम=bathroom; पार्क=park; स्मारक=monument
सासू/सासरे/सून/वहिनी=woman; पणजी=very old grandmother; पणजोबा=very old grandfather; जुळ=*twin; गरोदर=*pregnant; टक्कल=bald head; टॅटू=tattoo; खिचडी=khichdi; उपमा=upma; थालीपीठ=thalipeeth; मोबाइल=mobile phone; व्हीलचेअर=wheelchair; काठी=walking stick; शिडी=ladder; दोरी=rope; चाक=wheel; टायर=tyre; शिट्टी=whistle; चावी=key; पैसे/नोटा=money
गोल=*round; लांब=*long; उघड=*open; रिकाम=*empty; मुखवटे=mask; फ्रीज=refrigerator; कपाट=cupboard; गोधडी/चादर=blanket; उशी=pillow; सापडल=; रोषणाई=decorative lights at night; दिव्यांची माळ=string of lights; पडदा/पडद=curtain; छायाचित्रकार=photographer; स्कार्फ/ओढणी/दुपट्ट=scarf; जीन्स=jeans; टाय=tie; हेल्मेट=helmet; लाईफ जॅकेट=life jacket
बारिश=rain; छाता/छाते=umbrella; बच्च=children; लड़का/लड़के=boy; लड़की/लड़किय=girl; औरत=woman; आदमी=man; दूल्हा/दूल्हे=groom; दुल्हन=bride; शादी=wedding; दादी/नानी=grandmother; दादाजी/नाना=grandfather; मां/माँ=mother; पिता=father; बेटा/बेटे=boy; बेटी=girl; दोस्त=friends; पेड़=tree; पहाड़=mountain; घास=grass; सड़क=street; दीवार=wall; दीया/दीये/दीप=oil lamps; पटाख=fireworks; मछल=fish; कुत्त=dog; बिल्ल=cat; शेर=lion; पेड=tree; खाना/खान=food; खेलत=playing; नाचत=dancing; पहन=wearing; नाव में=in a boat; झील=lake; बाज़ार=market; किताब=book; पहने=wearing; बैठ=sitting; सोत=sleeping; दौड़त=running; तैरत=swimming
"""

# Ordinary things in Marathi: what is left of a description without them is what sets it apart.
BACKGROUND = (
    "फोटो", "एका माणसाचा फोटो", "लोकांचा फोटो", "माणूस", "बाई", "मूल", "रस्ता", "घरातील खोली", "इमारत", "गवत आणि झाडे",
    "आकाश", "भिंत", "टेबलावरील वस्तू", "चेहरा जवळून", "बाहेर उभे असलेले लोक", "घरात बसलेले लोक", "मजकूर",
    "कशाचा तरी फोटो", "घरी कुटुंब", "कपडे", "दुकान", "पाणी", "रस्ता आणि गाड्या", "ऑफिस", "गर्दी",
)  # fmt: skip

# Words that only join others, or that say that it is a photo.
_NOTHING = (
    "आणि व तसेच च ही हा हे ह्या या तो ती ते त्या की का में के की को से और एक साथ पर मे आहे आहेत असलेल असलेला असलेली असलेले "
    "होता होती होते फोटो फोटोज छायाचित्र छायाचित्रे दाखवा शोधा सर्व सगळे सगळ्या माझा माझी माझे माझ्या आमचा आमची आमचे आमच्या वेळ वेळी"
)
_PLACES = {
    "खाली": "under", "समोर": "in front of", "जवळ": "near", "मागे": "behind", "शेजारी": "beside", "बरोबर": "with",
    "सोबत": "with", "आत": "inside", "बाहेर": "outdoors", "मध्ये": "in", "मध्य": "in",
}  # fmt: skip


def _read() -> tuple[dict[str, tuple[str, bool]], int]:
    found: dict[str, tuple[str, bool]] = {}
    for entry in _WORDS.replace("\n", ";").split(";"):
        if "=" in entry:
            words, english = entry.strip().split("=")
            for word in words.split("/"):
                found.setdefault(word.replace("ऱ", "र"), (english.lstrip("*"), english.startswith("*")))
    return found, max(len(w.split()) for w in found)


WORDS, LONGEST = _read()
NOTHING = frozenset(w.replace("ऱ", "र") for w in _NOTHING.split())
PLACES = _PLACES
