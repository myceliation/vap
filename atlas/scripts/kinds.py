"""Shared sorting of closed businesses into the smaller map categories (added December 2026).

Used by add_layers.py and ne_regions.py for Overture "permanently closed" listings, and by
fetch_more_classes.py for OpenStreetMap shops, theaters and daycares tagged disused or abandoned.

Categories (keys in meta["cats"], created by add_status.py):
  shop     Bookstores, video, game, record and collector shops, flea markets
  theatre  Theaters, cinemas and drive-ins
  daycare  Daycares, nurseries and preschools
  cafe     Cafes, coffee shops, bakeries and ice cream
  warehouse Warehouses, depots and storage
  lab      Laboratories, research sites and observatories
  nightlife (existing) also takes adult stores
  collection (existing) takes museums, libraries, archives and galleries wherever they were filed

recat() re-sorts a finished place by its label and name; retag.py applies it to the built map data.
"""
import re

NEW_CATS = [("shop", "Bookstores, video, game, record and collector shops, flea markets"),
            ("theatre", "Theaters, cinemas and drive-ins"),
            ("daycare", "Daycares, nurseries and preschools"),
            ("cafe", "Cafes, coffee shops, bakeries and ice cream"),
            ("warehouse", "Warehouses, depots and storage"),
            ("lab", "Laboratories, research sites and observatories")]

NIGHT = {"bar", "lounge", "nightlife_venue", "dance_club", "adult_entertainment_venue", "casino", "brewery", "music_venue", "pub", "karaoke", "hookah_lounge"}

# Overture basic categories are snake_case words; match on the words, not exact names, so new
# Overture releases with slightly different names still sort the same way.
_CAT = [
    ("nightlife", r"adult_(store|shop|entertainment)|sex_shop|erotic|lingerie_adult|strip_club"),
    ("daycare", r"day_?care|child_care|childcare|preschool|nursery_school|kindergarten|montessori"),
    ("theatre", r"movie_theat|cinema|drive_in_theat|theat(er|re)|performing_arts|opera|playhouse|concert_hall"),
    ("collection", r"museum|librar|archive|art_gallery|historical_society|planetarium"),
    ("lab", r"laborator|research_(institute|center|centre|facility)|observatory"),
    ("warehouse", r"warehouse(?!_club)|self_storage|storage_facility|distribution_cent|freight_terminal"),
    ("cafe", r"cafe|coffee|tea_(room|house)|bubble_tea|juice_bar|non_alcoholic_beverage|ice_cream|donut|bakery|dessert"),
    ("shop", r"book|flea_market|swap_meet|antique|thrift|second_hand|used_book|consignment|pawn|video_(game|rental|store|and)|dvd|vhs|movie_rental|game_store|"
             r"board_game|tabletop|hobby|comic|collectib|trading_card|card_shop|coin_(dealer|shop|store)|numismat|stamp_(dealer|shop|store)|philatel|"
             r"toy_store|record_store|vinyl|music_store|memorabilia|anime|manga|model_shop"),
]
_NAME = [
    ("nightlife", r"\badult (books?|video|store|boutique)|\bxxx\b|\bsex shop|\berotic"),
    ("daycare", r"\bday ?care\b|\bchild ?care\b|\bpreschool\b|\bnursery school\b|\blearning cent(er|re)\b|\bmontessori\b|\bkiddie academy\b"),
    ("theatre", r"\bcinemas?\b|\bdrive[- ]in\b|\btheat(er|re)\b|\bplayhouse\b|\bmovies?\b|\bmultiplex\b"),
    ("shop", r"\bbooks?(store| shop)?\b|\bflea market\b|\bswap meet\b|\bantiques?\b|\bthrift\b|\bblockbuster\b|\bhollywood video\b|"
             r"\bvideo (store|rental|city|world|connection)\b|\bvideo ?ezy\b|\bmovie gallery\b|\bfamily video\b|\bgame ?stop\b|\bgamestop\b|"
             r"\bgames?\b|\bcomics?\b|\bcollectibles?\b|\bhobby\b|\brecords?\b|\bvinyl\b|\bcoins?\b|\bcards? (shop|store)\b|\btoys?\b|\bfye\b|\bsam goody\b|\btower records\b|\bborders\b"),
]
_CATRX = [(k, re.compile(rx)) for k, rx in _CAT]
_NAMERX = [(k, re.compile(rx, re.I)) for k, rx in _NAME]
# names that look like shops but are not (restaurants called "Books & Brews" stay in their own category through cat)
_FOODISH = re.compile(r"restaurant|cafe|coffee|bakery|food|pizza|diner|deli|grill|bar$|pub$|brewery", re.I)


def subcat(cat, name=""):
    """Return 'shop', 'theatre', 'daycare', 'nightlife' or None for an Overture category and business name."""
    c = re.sub(r"[^a-z]+", "_", (cat or "").lower()).strip("_")   # Foursquare labels ("Video Store") read like Overture's ("video_store")
    if c in NIGHT:
        return "nightlife"
    for k, rx in _CATRX:
        if rx.search(c):
            return k
    # fall back on the name only for vague categories (shopping, retail, store, None, education)
    if c in ("", "shopping", "retail", "store", "specialty_store", "shop", "education", "school", "entertainment", "arts_and_entertainment",
             "community_service", "social_service", "child_service", "event_venue", "landmark_and_historical_building"):
        for k, rx in _NAMERX:
            if rx.search(name or "") and not (k == "shop" and _FOODISH.search(c)):
                return k
    return None


# OpenStreetMap tags for fetch_more_classes.py
OSM_SHOP = "books|second_hand|video|video_games|games|collector|antiques|comics|music|toys|hobby|anime|model|frame|charity|pawnbroker|stamps|coins|trade|tabletop"
OSM_THEATRE = "cinema|theatre"
OSM_DAYCARE = "kindergarten|childcare"
OSM_MARKET = "marketplace"


# ---- re-sorting finished places by their label (and, for vague labels, their name) ----
# Only places filed in these general categories are moved; a "Former museum" inside a military site stays military.
GENERAL = {"business", "closedbiz", "building", "institution", "civic", "recreation", "amuse"}
_LAB = [
    ("cafe", r"cafe|coffee|tea ?(room|house)|juice bar|non alcoholic beverage|ice cream|donut|bakery|dessert"),
    ("nightlife", r"\badult\b|erotic|strip ?club|sex shop|night ?club|(?<!sushi )(?<!salad )(?<!snack )(?<!nail )(?<!oyster )(?<!candy )(?<!hotel )\bbar\b(?! association)|\bpub\b|tavern|lounge|cabaret|biergarten|casino|music venue|brewery|brewpub"),
    ("daycare", r"child ?care|kindergarten|day ?care|preschool|nursery school"),
    ("theatre", r"movie theat|theat(er|re)|cinema|drive-in|playhouse|opera house|concert hall|amphitheat"),
    ("collection", r"museum(?! list|'s list)|librar|archive|galler(y|ies)|historical society|planetarium"),
    ("lab", r"laborator|research|observatory|experiment station"),
    ("warehouse", r"warehouse(?! club)|storage (facility|rental|unit|service)|self storage|distribution|\bdepot\b|\bhangar\b"),
    ("shop", r"\bbooks?\b|bookstore|video|\bgames?\b|\btoys?\b|hobby|comic|antique|second hand|thrift|charity|collector|collectib|record (store|shop)|vinyl|music (and video )?store|"
             r"\bmusic$|flea|marketplace|pawn|anime|trading card|stamps|coins|memorabilia"),
]
_LABRX = [(k, re.compile(rx, re.I)) for k, rx in _LAB]
_NOT = re.compile(r"diagnostic|imaging|dental|medical|land, now|fitness|storage tank|video production|game(s)? (room|venue)|video game arcade", re.I)
_VAGUE = re.compile(r"^(closed|disused|abandoned|former|vacant) (shop|shopping|store|storefront|specialty store|retail|business|arts and entertainment|event venue|building|commercial|office)( \(|$)|^vacant storefront|^closed business", re.I)
_NAME2 = _NAMERX + [(k, re.compile(rx, re.I)) for k, rx in (
    ("collection", r"\bmuseum\b|\blibrary\b|\barchives?\b|\bgallery\b|\bhistorical society\b"),
    ("lab", r"\blaborator(y|ies)\b|\bresearch (center|centre|institute|station)\b|\bobservatory\b"),
    ("warehouse", r"\bwarehouse\b|\bself[- ]storage\b|\bstorage\b|\bdistribution cent(er|re)\b|\bdepot\b"),
    ("cafe", r"\bcaf[eé]\b|\bcoffee\b|\bespresso\b|\bbakery\b|\bdonuts?\b|\bice cream\b|\bcreamery\b|\bstarbucks\b|\bdunkin"),
)]


def recat(cat, label, name=""):
    """New category key for a finished place, or None to leave it where it is.
    cat is the place's current category key, label its kind line ("Closed coffee shop"), name its name."""
    lab = label or ""
    if cat == "industry":      # only warehouses and laboratories leave the industry category
        for k, rx in _LABRX:
            if k in ("warehouse", "lab") and rx.search(lab) and not _NOT.search(lab): return k
        return None
    if cat not in GENERAL or _NOT.search(lab): return None
    for k, rx in _LABRX:
        if rx.search(lab): return None if k == cat else k
    if _VAGUE.search(lab) and not (name or "").startswith("Near "):   # "Near X" names a neighbour, not the place
        for k, rx in _NAME2:
            if rx.search(name or ""): return k
    return None
