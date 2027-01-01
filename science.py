"""Rules for the second section of the page: neuroscience, pharmacology, microbiology, PhD positions and related lab work.

Edit the words here to widen or narrow what it shows. scan.py uses this file; you don't run it yourself.
"""
import re

PHD_POST = re.compile(r"\bph\.?\s?d\.?\b.{0,60}\b(positions?|students?|studentships?|candidates?|fellow\w*|programme?|admissions?|projects?|opportunit\w+|scholarships?|openings?)\b|\b(positions?|studentships?|student) .{0,30}\bph\.?\s?d\b|^ph\.?\s?d\b|(?<!post )(?<!post-)\bdoctoral (student\w*|candidate|researcher|position|fellow\w*|programme?|training)|\bstudentship\b", re.I)

# Clear titles, always kept. The first match names the area.
AREAS = [
    ("Neuroscience", r"\bneuro(?!log(y|ist)\b|surg|radiol|diagnos|crit)\w*|\bneuron(s|al)?\b|\bneural (coding|dynamics|circuits?|computation|stem|systems?)\b|\bbrain\b.*\b(research\w*|scien\w*|lab\w*|develop\w*|immunity|disease|phd|doctoral)\b|\b(research|scien\w*|phd|doctoral)\b.*\bbrain\b|\bsynap\w+|\bcomputational psychiatry\b|\bpsychopharmac\w*|\bpsychedelic\w*|\bseroton\w+|\balzheimer|\bparkinson"),
    ("Pharmacology & drug discovery", r"\bpharmacolog(y|ist|ical)\b|\bgpcrs?\b|\breceptor\b|\bpre-?clinical (research|scien\w*|stud\w*|associate|pharm\w*)|\bdrug discovery\b.*\b(research|associate|scientist|intern\w*|biolog\w*|assistant)\b|\btoxicolog(y|ist)\b|\bvivarium\b|\bin vivo\b|\bage?ing (biology|research)\b"),
    ("Microbiology & infectious disease", r"\b(microbio|bacterio|viro|myco|parasito)log(y|ist|ists|ical)\b|\bmicrobiome\b|\bmicrobial\b|\binfectious diseases? (research|scien|lab)|\bantimicrobial|\bvaccines?\b.*\b(research|scien|lab|develop|intern)|\bfermentation\b|\bsterility\b|\bpathogen"),
    ("Molecular & cell biology", r"\b(molecular|cell(ular)?|cancer|tumou?r|structural|synthetic|discovery|in vitro|vector|plant|protein) (biolog\w*|scien\w*)\b|\bbiologists?\b|\bbiolog(y|ics)\b.*\b(research|associate|scientist|intern|technician|assistant|analyst)\b|\bimmunolog(y|ist)\b|\bbiochemis\w+|\bgenomics?\b|\bcell (culture|therapy|line)\b|\bassay\b|\bgene (editing|therapy)\b|\bbioanalytic\w*|\bbiomedical (research|scien\w*)\b|\blife sciences? (intern|research|associate|fellow)"),
]
# Broader titles, kept only if the description mentions at least two kinds of lab or life science work.
BROADER = [
    ("Predoctoral & trainee", r"\bpre-?doc\w*|\b(junior|project) research fellow\b|\bjrf\b|\bproject (associate|assistant|scientist)\b|\bpa-i+\b|\b(visiting|guest) (researcher|scholar|student)\b|\b(international|graduate|research) (\w+ ){0,2}trainee\b|\bjoint lab\w* fellow\b|\byoung professional\b|\bstaff research associate\b|\bresearch officer\b"),
    ("PhD positions", PHD_POST.pattern),
    ("Imaging & data", r"\b(bio-?)?(imaging|image|microscopy) (\w+ )?(specialist|scientist|analyst|associate|technician|assistant)\b|\bjunior data analyst\b"),
    ("Science writing", r"\b(medical|scientific|science|regulatory) (writer|writing|editor)\b"),
    ("Teaching & lab instruction", r"\bteaching (assistant|associate|fellow)\b|\blab(oratory)? (instructor|demonstrator)\b"),
    ("Clinical research", r"\bclinical (research|trials?|studies|study|data) (\w+ )?(coordinator|associate|assistant|intern|specialist|fellow)\b|\bclinical (research )?intern"),
    ("Quality & manufacturing", r"\b(quality (control|assurance)|qc|qa|environmental monitoring|bioprocess\w*|process development|upstream|downstream|manufacturing sciences?|cell processing)\b.{0,40}\b(analyst|associate|technician|scientist|intern|specialist|co-?op|technologist)\b"),
    ("Research & lab", r"\bresearch (\w+ ){0,2}(associate|assistant|technician|technologist|scientist|specialist|intern(ship)?|fellow(ship)?|aide|trainee|coordinator|staff)\b|\blab(oratory)? (\w+ )?(technician|assistant|associate|analyst|scientist|specialist|technologist|intern(ship)?|aide|coordinator|manager|operations)\b|\b(associate|assistant|junior) scientist\b|\bscientist\b|\bscientific (intern|associate|analyst|curator)|\bbiocurator\b|\bpost-?bac\w*|\b(r&d|research|science|scientific|discovery|biotech\w*|biology|lab\w*|clinical|quality)\b.*\b(intern(ship)?s?|co-?op|fellow(ship)?|trainee)\b|\b(intern(ship)?|co-?op|fellow(ship)?|trainee)\b.*\b(r&d|research|scien\w+|discovery|biotech\w*|biology|lab\w*|clinical|quality)\b"),
]
NEVER = r"\b(software|sales|account (executive|manager)|recruit\w+|nurs(e|ing)|rn|physician|surgeon|surgery|neurolog(y|ist)|neurosurg\w*|(?<!computational )(?<!translational )(?<!molecular )psychiatr\w*|professor|faculty|lecturer|teacher|(?<!lab )(?<!laboratory )instructor|attorney|legal|marketing|phlebotom\w*|veterinarian|pharmacist|dental|therapist|sonograph\w*|radiolog\w*|driver|custodian|security|account(ant|ing)|medical (director|science liaison)|field service|hardware|electrical|mechanical|data center|(machine learning|ai|ml|applied|data|decision|quantitative) (research )?scientist|user research\w*|ux|market research)\b"
WORK = [
    r"\bmicrobiolog\w*|\bmicrobial\b", r"\bbacteri\w*|\bpathogens?\b|\bvir(us|uses|al|ology)\b|\bfung(i|al)\b", r"\baseptic|\bsterile\b|\bbiosafety\b|\bbsl-?[123]\b", r"\bq?pcr\b|\bdna\b|\brna\b|\bcrispr\b|\bcloning\b|\bsequencing\b",
    r"\bcell culture|\btissue culture|\bcell lines?\b|\bmammalian cells?\b", r"\belisa\b|\bwestern blot|\bimmuno(assay|histochem|fluoresc|log)\w*|\bassays?\b", r"\bneuro(scien|n|nal|bio|degen|log)\w*|\bbrain\b", r"\bmicroscop\w*|\bflow cytometry\b|\bimaging\b.*\bcells?\b",
    r"\b(degree|bs|ba|ms|msc|master'?s|bachelor'?s|phd|ph\.d\.?)\b.{0,80}\b(biology|microbiology|life sciences?|biological sciences?|biochemistry|neuroscience|biotechnology)\b", r"\bin vivo\b|\bmouse\b|\brodents?\b|\banimal (models?|studies|handling)\b", r"\bg[mlc]p\b|\bgood (manufacturing|laboratory|clinical) practice", r"\bwet[- ]lab|\blaborator(y|ies)\b|\bprotein (purification|expression)|\bchromatograph\w*|\bhplc\b",
]
AREAS = [(n, re.compile(p, re.I)) for n, p in AREAS]
BROADER = [(n, re.compile(p, re.I)) for n, p in BROADER]
NEVER, WORK = re.compile(NEVER, re.I), [re.compile(p, re.I) for p in WORK]

# Employers where it's worth searching for lab work as well as data work.
EMPLOYER = re.compile(
    r"bio(?!metric)|thera(?!no)|pharm|genom|genet|medic(?!are)|health|hospital|clinic|cancer|universit|college|institut|scien|vaccin|immun|neuro|diagnos|laborator|oncolog|virolog|\bcell|\bgene|"
    r"\b(pfizer|merck|moderna|amgen|roche|novartis|gsk|glaxo|astrazeneca|sanofi|abbvie|lilly|bristol|regeneron|vertex|gilead|takeda|illumina|thermo fisher|danaher|agilent|labcorp|quest|iqvia|charles river|eurofins|"
    r"catalent|lonza|ginkgo|battelle|abbott|johnson & johnson|becton|bd\b|hologic|qiagen|broad|scripps|salk|allen|mayo|cedars|sloan|nestl|pepsi|general mills|ecolab|bayer|corteva|cargill|kaiser|sutter|resmed|stryker|medtronic|boston scientific|"
    r"perkinelmer|revvity|waters|emd|biogen|novo nordisk|boehringer|teva|zoetis|idexx|elanco|leidos|mitre|rand|berkeley|livermore|argonne|oak ridge|brookhaven|jackson lab|whitehead|hhmi|howard hughes|janelia|neuralink|embl|crick|septerna|isomorphic|arc institute|altos|calico|newlimit|alector|neumora|compass pathways|gladstone|buck)\b", re.I)
SEARCHES = ("neuroscience", "pharmacology", "microbiology", "research associate", "laboratory", "internship")


def area(title):
    return None if NEVER.search(title) else next((n for n, rx in AREAS if rx.search(title)), None)


def broader(title):
    return None if NEVER.search(title) else next((n for n, rx in BROADER if rx.search(title)), None)


def lab_kinds(text):
    return sum(1 for rx in WORK if rx.search(text))


# Skills and topics to look for in a posting. The page shows the ones it finds and can sort by how many there are.
# (what the page shows, words to look for, points)
FIT = [
    ("Neuronal culture", r"\b(primary|neuronal?|cortical|hippocampal) (\w+ ){0,2}cultures?\b|\bcultured neurons\b|\bslice (and primary )?cultures?\b", 3),
    ("Serotonin", r"\bseroton\w+|\b5-?ht\w*", 3), ("Psychedelics", r"\bpsychedelic\w*|\bpsilocybin\b|\bpsilocin\b|\blsd\b|\bhallucinogen\w*", 3),
    ("GPCR / receptor pharmacology", r"\bgpcrs?\b|\bg[- ]protein[- ]coupled\b|\breceptor (pharmacology|screening|signal\w*)|\bbiased (agonis\w+|signal\w+)", 3), ("Neuropharmacology", r"\bneuro-?pharmac\w*|\bpsychopharmac\w*", 3),
    ("Neuromodulation", r"\bneuro-?modulat\w*", 2), ("Synaptic plasticity", r"\bsynap\w+", 2), ("Computational neuroscience", r"\bcomputational (neurosci\w*|psychiatry|model\w*)|\bneural (coding|dynamics|computation)\b|\bneuro-?informatics\b", 3),
    ("Neurodegeneration / ageing", r"\bneuro-?degenerat\w*|\balzheimer\w*|\bparkinson\w*|\bage?ing\b", 2), ("Neuroimmunology", r"\bneuro-?(immun|inflamm)\w*|\bmicroglia\w*", 2), ("Gut-brain axis", r"\bgut[- ]brain\b|\bmicrobiome\b", 2),
    ("AAV / viral vectors", r"\baavs?\b|\bviral (vectors?|transduction|tools)|\badeno-associated", 2), ("Immunostaining", r"\bimmuno-?(cyto|histo|fluoresc|stain)\w*", 2), ("Fluorescence microscopy", r"\b(fluorescen\w+|confocal|light|live[- ]cell) (\w+ )?(microscop\w*|imaging)|\bmicroscop\w*", 2),
    ("Image analysis", r"\bimagej\b|\bfiji\b|\bimage (analysis|processing|quantification)", 2), ("Reporter / cell assays", r"\breporter assays?\b|\bcell[- ]based assays?|\bassay development\b|\bhigh[- ]throughput screen\w*", 2),
    ("PCR / genotyping", r"\b(rt-?|q|qrt-?)?pcr\b|\bgenotyp\w*", 1), ("Western blot", r"\bwestern blot\w*|\bsds-?page\b", 1), ("Cloning / plasmids", r"\bcloning\b|\bplasmids?\b|\brestriction (mapping|digest)", 1),
    ("Mouse work", r"\b(mice|mouse|rodents?|murine)\b", 2), ("Behavioural testing", r"\bbehaviou?ral? (test\w*|assay\w*|analys\w*|experiment\w*|neurosci\w*|phenotyp\w*)|\brotarod\b|\by-?maze\b", 2), ("Aseptic technique", r"\baseptic\b|\bsterile technique", 1),
    ("GraphPad / statistics", r"\bgraphpad\b|\bstatistical analys\w*", 1), ("Bioinformatics", r"\bbioinformatic\w*|\bsequence analysis\b|\bblast\b", 1), ("Python / MATLAB", r"\bpython\b|\bmatlab\b", 1),
]
FIT = [(n, re.compile(p, re.I), w) for n, p, w in FIT]


def fit(text):
    """[points, [what matched, strongest first]]"""
    hits = sorted(((w, n) for n, rx, w in FIT if rx.search(text)), key=lambda x: -x[0])
    return [sum(w for w, _ in hits), [n for _, n in hits[:6]]]


PLACES = [
    ("uk", r"\b(united kingdom|uk|england|scotland|wales|northern ireland|london|cambridge, (uk|gb)|oxford|edinburgh|glasgow|hinxton|cardiff|bristol|leeds|exeter|brighton|manchester, (uk|gb|england))\b"),
    ("europe", r"\b(germany|france|spain|portugal|italy|poland|romania|netherlands|belgium|luxembourg|sweden|norway|denmark|finland|iceland|ireland|switzerland|austria|czech\w*|slovakia|slovenia|hungary|greece|croatia|serbia|bulgaria|lithuania|estonia|latvia|cyprus|malta|berlin|munich|heidelberg|hamburg|bonn|cologne|g[oö]ttingen|t[uü]bingen|frankfurt|rome|grenoble|lyon|bordeaux|lausanne|gothenburg|uppsala|lund|aarhus|oslo|bergen|helsinki|leiden|utrecht|rotterdam|groningen|nijmegen|maastricht|ghent|antwerp|prague|budapest|porto|paris|madrid|barcelona|lisbon|amsterdam|vienna|zurich|basel|geneva|stockholm|copenhagen|milan|dublin|brussels|leuven|warsaw|europe)\b"),
    ("canada", r"\b(canada|toronto|vancouver|montr[eé]al|ottawa|calgary|edmonton|ontario|quebec|british columbia|alberta)\b"),
    ("gulf", r"\b(united arab emirates|uae|dubai|abu dhabi|saudi arabia|riyadh|jeddah|thuwal|qatar|doha|kuwait|bahrain|oman|egypt|jordan)\b"),
    ("india", r"\b(india|bengaluru|bangalore|hyderabad|pune|mumbai|delhi|chennai|kolkata|lucknow|noida|gurgaon|gurugram|mohali|telangana|karnataka|maharashtra|haryana|kerala|tamil nadu|uttar pradesh|west bengal|gujarat|punjab)\b"),
]
PLACES = [(n, re.compile(p, re.I)) for n, p in PLACES]


def places(loc, region):
    """Every part of the world a listing names, so a job in two countries shows up under both."""
    return [n for n, rx in PLACES if rx.search(loc or "")] + (["us"] if region == "us" else [])


OPEN = re.compile(r"\b(all|any) nationalit(y|ies)\b|\b(regardless|irrespective) of (\w+,? ){0,6}nationality|\binternational (applicants?|candidates?|students?) (are |is )?(\w+ )?(welcome|encouraged|eligible|invited)|\b(visa|relocation) (support|assistance|package|allowance)|\bfrom (all over|around) the world\b|\bmobility rule\b", re.I)
HOME = re.compile(r"\bnot (available|open) to (overseas|international|non-(uk|eu|eea))|\b(uk|home|eu|eea|domestic)( and (uk|eu|irish|home))? (students?|applicants?|candidates?|residents?|citizens?|nationals?|fee[- ]status)( \w+)? only\b|\bonly (open|available) to (uk|home|eu|domestic|us|u\.s\.)", re.I)
LOCAL = re.compile(r"\b(must|need to|should|required to) (already )?(have|hold|possess|be)\b[^.]{0,40}\b(right|authori[sz](ed|ation)|eligible|permission|permit)( to)?( live and| legally)? work in\b", re.I)




def level(title, usual):
    """Same levels as the data section, with internships and fellowships on their own."""
    t = title.lower()
    if re.search(r"\b(intern|interns|internship|internships|co-?op)\b", t): return "Internship"
    if PHD_POST.search(t) and not re.search(r"\bpost[-\s]?doc|\bpost-?bac|\bpre-?doc", t): return "PhD position"
    if re.search(r"\bpre-?doc\w*|\bjunior research fellow\b|\bjrf\b", t): return "Fellowship"
    if re.search(r"\b(intern|interns|internship|internships|co-?op|trainee|post-?bac\w*)\b", t): return "Internship"
    if re.search(r"\bpost[-\s]?doc\w*", t): return "Postdoc"
    if re.search(r"\bfellow(ship)?s?\b", t): return "Fellowship"
    if re.search(r"\b(technician|assistant|aide)\b", t) and usual == "Mid / unstated": return "Entry"
    return usual


STUDENT = re.compile(
    r"\b(must be|currently|be|are you|actively|presently)\s+(currently |actively |presently )?(enrolled|pursuing|a (current|full-?time) student|matriculated)\b|\b(enrolled|enrollment) (full-?time |at least )?in an? (accredited|undergraduate|graduate|degree|bachelor|master|college|university)|"
    r"\bcurrent(ly)? (undergraduate|graduate|college|university|phd|master'?s) students?\b|\breturn(ing)? to school\b|\bworking towards? an? (\w+ )?(degree|bachelor|master|ph)", re.I)
GRADUATE_OK = re.compile(r"\brecent(ly)? graduat\w+|\b(enrolled|pursuing)\b[^.]{0,80}\bor (have |has |recently |a )*(recent(ly)? )?(completed|graduat|received|earned|obtained)|\bgraduated within\b|\bwithin \w+ (months|years?) of graduat", re.I)
PHD = re.compile(r"\bph\.?\s?d\.?\b", re.I)
LOWER = re.compile(r"\b(master'?s?|m\.?s\.?c?|bachelor'?s?|b\.?s\.?c?|b\.?a\.?|undergraduate|associate'?s degree)\b(?! excel| office| word| teams)", re.I)


def needs(title, text):
    """'student' if you must still be studying, 'phd' if only a PhD will do, 'home' if closed to people from
    abroad, 'local' if you must already be allowed to work in the country, otherwise ''."""
    if HOME.search(text): return "home"
    if re.search(r"\bph\.?d\.?\b.{0,12}\bintern|\bintern\w*\b.{0,12}\bph\.?d\b", title, re.I): return "student"
    if PHD_POST.search(title) and not re.search(r"\bpost[-\s]?doc|\bintern", title, re.I): return ""
    if re.search(r"\bpost[-\s]?doc", title, re.I): return "phd"
    if STUDENT.search(text) and not GRADUATE_OK.search(text): return "student"
    if PHD.search(text) and not LOWER.search(text): return "phd"
    return "local" if LOCAL.search(text) and not OPEN.search(text) else ""