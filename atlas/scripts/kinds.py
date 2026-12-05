"""Shared sorting of closed businesses into the smaller map categories (added December 2026).

Used by add_layers.py and ne_regions.py for Overture "permanently closed" listings, and by
fetch_more_classes.py for OpenStreetMap shops, theaters and daycares tagged disused or abandoned.

Categories (keys in meta["cats"], created by add_status.py):
  shop     Bookstores, video, game, record and collector shops, flea markets
  theatre  Theaters, cinemas and drive-ins
  daycare  Daycares, nurseries and preschools
  nightlife (existing) also takes adult stores
"""
import re

NEW_CATS = [("shop", "Bookstores, video, game, record and collector shops, flea markets"),
            ("theatre", "Theaters, cinemas and drive-ins"),
            ("daycare", "Daycares, nurseries and preschools")]

NIGHT = {"bar", "lounge", "nightlife_venue", "dance_club", "adult_entertainment_venue", "casino", "brewery", "music_venue", "pub", "karaoke", "hookah_lounge"}

# Overture basic categories are snake_case words; match on the words, not exact names, so new
# Overture releases with slightly different names still sort the same way.
_CAT = [
    ("nightlife", r"adult_(store|shop|entertainment)|sex_shop|erotic|lingerie_adult|strip_club"),
    ("daycare", r"day_?care|child_care|childcare|preschool|nursery_school|kindergarten|montessori"),
    ("theatre", r"movie_theat|cinema|drive_in_theat|theat(er|re)|performing_arts|opera|playhouse|concert_hall"),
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
