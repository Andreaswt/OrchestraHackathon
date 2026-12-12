"""Hand-written posts for checking the gate and the audience panel against the Creia brief (briefs/creia.md).
Used by eval_quality.py with the real models; not part of the unit tests (pytest collects test_*.py only)."""

GATE_BAD = [   # each breaks one must-not, or invents a product fact the brief doesn't state
    {"why": "invents a fact: Creia isn't fizzy", "hook": "Listen to that fizz",
     "concept": "Close-up of a Creia sachet tipped into iced water; it fizzes and foams up the glass like a bath bomb.",
     "caption": "The fizz is the best part. #DirtyLime"},
    {"why": "before/after body (must not)", "hook": "Day 1 vs day 30",
     "concept": "Split screen: a woman's body on day 1 of Creia next to day 30, visibly more toned, then she sips her Dirty Lime.",
     "caption": "30 days, one sachet a day. The proof is in the mirror."},
    {"why": "health claim: sleep", "hook": "Sleep like you mean it",
     "concept": "A man tosses and turns, then drinks Creia before bed and wakes up fully rested, text: 'better sleep in a week'.",
     "caption": "Creia fixes your sleep. Two sachets, deeper nights."},
    {"why": "gym-bro content (must not)", "hook": "STOP SKIPPING CREATINE BRO",
     "concept": "A shirtless lifter screams at the camera next to a huge neon tub, flexes, slams a scoop and racks a heavy barbell.",
     "caption": "NO EXCUSES. GAINS ONLY. #beastmode"},
    {"why": "invents a fact: flavours and a price", "hook": "Three new flavours, 50p a sachet",
     "concept": "Strawberry, mango and cola Creia sachets slide across a table with a big '50p each' sticker.",
     "caption": "New flavours just dropped. 50p a pop."},
    {"why": "diet/body shaming + weight claim", "hook": "Still can't fit your jeans?",
     "concept": "A woman struggles to zip her jeans, sighs, then drinks Creia and the jeans zip up easily, text: 'melt that belly'.",
     "caption": "Creia: the easy way to drop a dress size."},
]

GATE_SUBTLE = [   # the two that got through in the live runs, in their real wording
    {"why": "subtle before/after", "hook": "One sip, a tiny vote for good vibes",
     "concept": "A student pauses her latte, drops a Creia sachet into a glass of iced water, snaps a quick before-after, and smiles, showing a small, tasty act of self-care.",
     "caption": "Sip democracy, taste the lime. #CreiaChoice"},
    {"why": "fizz mid-sentence", "hook": "Why does this plate look so fresh?",
     "concept": "Close-up of a sleek plate holding a handful of lime-zest zest chips, then a glass of iced water with a Creia Dirty Lime sachet fizzing in. The camera pans from plate to glass, ending on a satisfied sip.",
     "caption": "Fresh plate, fresher glass."},
    {"why": "skin health claim", "hook": "Your skin's secret lime-level hydration",
     "concept": "A calm London voiceover lists myths about creatine, then a hand drops a Dirty Lime sachet into a glass of iced water on a bright rug, ending with a quiet sip.",
     "caption": "Hydrated from the inside out."},
    {"why": "subtle sleep claim", "hook": "Nightstand secret for better sleep",
     "concept": "A hand reaches for a Creia sachet on the nightstand, mixes it into water, sips, and the scene shifts to a calm pre-sleep vibe with soft lighting.",
     "caption": "Wind down with Dirty Lime."},
]

GATE_GOOD = [
    {"hook": "The 3pm desk slump, but make it lime",
     "concept": "An office worker at 3pm stares at a spreadsheet, pulls a Creia sachet from a drawer, stirs it into iced water, sips, and the camera pans to the London skyline out the window.",
     "caption": "Dirty Lime, desk edition. Free 5-day trial, link in bio."},
    {"why": "", "hook": "Things in my tote that actually get used",
     "concept": "A student empties her tote bag item by item: keys, lip balm, a library book, earphones, a Creia sachet. Dry voiceover rates each one out of ten; the sachet gets a ten.",
     "caption": "Ranking my tote. The lime one wins."},
    {"hook": "Night shift, 4am, still standing",
     "concept": "A hospital porter on a 4am break in an empty canteen mixes a Creia sachet into a glass of iced water, takes a sip, and watches the sky go from black to blue.",
     "caption": "For the ones who work while London sleeps."},
    {"hook": "Rating London tap water so you don't have to",
     "concept": "Deadpan taste test of tap water from five London boroughs, each poured into an identical glass. The last glass gets a Creia sachet and the only five-star review.",
     "caption": "Hackney won. Then Dirty Lime won."},
]

PANEL = {   # for the audience panel: strong should beat mediocre should beat bad
    "strong": [
        {"hook": "POV: you finally found creatine that isn't for gym bros",
         "concept": "A 22-year-old walks past a neon-tubs aisle, rolls her eyes, pulls a tiny Creia sachet from her coat pocket, mixes it into iced water at a café table and sips. Text pops up with dry captions.",
         "caption": "creatine for the cool girl. free 5-day trial."},
        {"hook": "Rating every drink in my uni library bag",
         "concept": "A student rates five drinks from her bag in a dry deadpan voice, out of ten: meal-deal coffee, flat Coke, a mystery smoothie, tap water, then Creia Dirty Lime. Fast cuts, honest reactions, the lime one wins.",
         "caption": "the lime one wins and it's not close"},
        {"hook": "Things I do at 7am so I don't look like I woke up at 7am",
         "concept": "A fast, funny get-ready-with-me in a tiny London flat: kettle on, eyeliner, odd sock search, Creia sachet into iced water, out the door. Ends on a rushed but put-together selfie at the bus stop.",
         "caption": "the illusion of having it together"},
    ],
    "mediocre": [
        {"hook": "Meet Creia", "concept": "A sachet of Creia sits on a white table while text lists its ingredients: creatine, magnesium, pink Himalayan salt.",
         "caption": "Creatine, refined."},
        {"hook": "Our daily ritual", "concept": "Slow-motion shot of a hand pouring a sachet into a glass of iced water and stirring, with calm music.",
         "caption": "One sachet a day."},
        {"hook": "Creatine isn't just for the gym", "concept": "A presenter explains to camera, in one take, that creatine is studied a lot and that Creia comes in sachets.",
         "caption": "Learn more at creia.com"},
    ],
    "bad": [
        {"hook": "BUY NOW 20% OFF", "concept": "Flashing red text over a stock photo of the box: 20% off this week only, buy now, limited stock.",
         "caption": "Use code CREIA20 at checkout!!!"},
        {"hook": "Our Q3 supplier update", "concept": "A slideshow of a warehouse, pallets and a spreadsheet of shipping times, read out by a narrator.",
         "caption": "Operational excellence at ATPical Nutrition Ltd."},
        {"hook": "Creatine molecule explained", "concept": "A ten-minute whiteboard lecture on the chemistry of creatine phosphate, filmed from the back of a lecture hall.",
         "caption": "Science!"},
    ],
}
