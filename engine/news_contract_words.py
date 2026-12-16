# news_contract_words.py
# The words for contract news (engine/news_contracts.py): headlines, stories, the lists, and
# what Bitter says about a deal. Same format as news_words.py: {fact} is filled in by the
# code (news_contracts._facts), #name# drops in a pick from another list, and
# ("text", "needs") lines are only used when those facts are true (and are favored then).
# Pieces named b_... come from bitter_words.py.
#
# Opinions and color are fine here; a line never adds a fact of its own. "He turned down
# more money" and the like only run when the engine recorded exactly that.

CONTRACT_BANK = {
    # ---- Pieces ---------------------------------------------------------------
    "con_m": [                                   # the money, as an insider says it
        ("{yrs_t}, {total}", "multi"), ("{yrs_t}, {total}, {gtd} guaranteed", "multi gtd_ok"),
        ("{yrs_t} and {total}, with {gtd} guaranteed", "multi gtd_ok"), ("{total} over {yrs_t}", "multi"),
        ("{apy} a year for {yrs_t}", "multi"), ("{yrs_t} at {apy} a year, {gtd} of it guaranteed", "multi gtd_ok"),
        ("{yrs_t}, {total}, all of it guaranteed", "multi full_gtd"),
        ("{total}, {gtd} guaranteed, {yrs_t}", "multi gtd_ok"),
        ("one year, {total}", "one"), ("one year, {total}, {gtd} guaranteed", "one gtd_ok"),
        ("{total} for one year", "one"), ("one year at {total}, fully guaranteed", "one full_gtd"),
        ("a one-year deal worth {total}", "one")],
    "con_src": ["per sources", "sources say", "I'm told", "per a source close to the talks", "per league sources",
                "a source confirms", "according to a source", "per multiple sources"],
    "con_open": ["Done deal:", "It's done:", "Breaking:", "News:", "Agreement reached:", "Here we go:",
                 "Just in:", "Confirmed:"],
    "con_story_m": [                             # the money, as a story says it
        ("a {years_t} contract worth {total}, with {gtd} guaranteed", "multi gtd_ok"),
        ("a {years_t}, {total} contract that averages {apy} a year", "multi"),
        ("a {years_t} deal worth {total} ({apy} a year), {gtd} of it guaranteed", "multi gtd_ok"),
        ("a {years_t}, {total} deal, all of it guaranteed", "multi full_gtd"),
        ("a {years_t} contract worth {total}", "multi"),
        ("a one-year contract worth {total}", "one"), ("a one-year, {total} deal", "one"),
        ("a one-year, {total} deal with {gtd} guaranteed", "one gtd_ok"),
        ("a one-year deal worth {total}, fully guaranteed", "one full_gtd")],
    "con_mid_m": [                               # ...in the middle of a sentence
        ("a {years_t}, {total} contract", "multi"), ("a {years_t}, {total} deal", "multi"),
        ("a {years_t} contract worth {total}", "multi"), ("a {years_t} deal worth {apy} a year", "multi"),
        ("a {years_t}, {total} deal ({gtd} guaranteed)", "multi gtd_ok"),
        ("a one-year, {total} contract", "one"), ("a one-year deal worth {total}", "one"),
        ("a one-year, {total} deal ({gtd} guaranteed)", "one gtd_ok")],

    # ---- Headlines ------------------------------------------------------------
    "con_head_fa": [
        "{city} signs {pos} {L}", "{L} to {city}: {yrs_t}, {total}", "{Nick} land {pos} {L}",
        ("{Nick} land {pos} {L} for {yrs_t}, {total}", "multi"), ("{L} and {city} agree: {total} over {yrs_t}", "multi"),
        ("{city} gives {pos} {L} {apy} a year", "multi"), ("{pos} {L} joins the {Nick} on a one-year deal", "one"),
        ("{city} gets {L} for one year, {total}", "one"), ("{L} leaves {prev_city} for {city}", "prev"),
        ("{L} trades {prev_city} for {city}, {total}", "prev"), ("{city} lures {pos} {L} from {prev_city}", "prev"),
        ("{city} wins the race for {L}", "n_ok"), ("{L} picks the {Nick} over the {over}", "over_ok"),
        ("{city} makes {L} the biggest signing yet", "top_all"), ("{L} cashes in with {city}: {apy} a year", "big multi"),
        ("{L} takes less to play for {city}", "less")],
    "con_head_back": [                           # he reached free agency and returned to his old team
        "{L} tests the market, then returns to {city}", "{L} comes back to {city}: {yrs_t}, {total}",
        "After a look around, {L} stays in {city}", "{Nick} bring back {pos} {L}", "{city} gets {L} back: {yrs_t}, {total}",
        ("{L} picks a return to {city} over the {over}", "over_ok"), "{pos} {L} is back with the {Nick}"],
    "con_head_keep": [
        "{city} re-signs {pos} {L}", "{L} stays in {city}: {yrs_t}, {total}", "{Nick} keep {pos} {L}",
        ("{L} stays put: {yrs_t}, {apy} a year", "multi"), ("{city} brings back {L} for one year", "one"),
        "{L} never reaches the market, re-signs with {city}", ("{city} pays to keep {L}: {total}", "multi"),
        ("{Nick} lock up {pos} {L} through {through}", "multi"), "{pos} {L} and the {Nick} get a deal done"],
    "con_head_ext": [
        "{city} extends {pos} {L}", "{L} gets his extension: {yrs_t}, {total}", "{Nick} extend {L} through {through}",
        "{L} signs a {total} extension in {city}", ("{city} locks up {pos} {L} a year early", "early"),
        "{L} and the {Nick}: {yrs_more} at {apy} a year", "{Nick} pay {pos} {L} before he can leave",
        "{L} isn't going anywhere: extension with {city}"],
    "con_head_tag": [
        "{city} tags {pos} {L}", "{Nick} use the franchise tag on {L}", "{L} tagged by {city} at {apy}",
        "Franchise tag for {pos} {L}", "{L} can't leave yet: {city} uses the tag", "{city} keeps {L} with the tag"],
    "con_head_long": [
        "{L} turns the tag into a long deal", "{city} and tagged {pos} {L} get it done: {yrs_t}, {total}",
        "{L}, {city} agree to {total} after the tag", "From tag to {yrs_t}: {L} signs with {city}"],

    # ---- The first sentence ---------------------------------------------------
    "con_lead_fa": [
        "The {T} signed {pos_word} {name}, {age}, to #con_story_m#.",
        "{pos_word} {name} is headed to {city} on #con_story_m#.",
        "Free agent {pos_word} {name} agreed to #con_mid_m# with the {T}.",
        "{name} is the newest member of the {Nick}: the {pos_word} signed #con_story_m#.",
        ("{pos_word} {name} is leaving the {prev_T} for the {T}, who gave him #con_story_m#.", "prev"),
        ("After his time with the {prev_T}, {pos_word} {name} signed #con_mid_m# with the {T}.", "prev"),
        ("The {T} signed {pos_word} {name} away from the {prev_T} on #con_story_m#.", "prev")],
    "con_lead_back": [
        "{pos_word} {name} looked around in free agency and came back to the {T} on #con_story_m#.",
        "The {T} let {name} see the market and still got him back: the {pos_word} signed #con_story_m#.",
        "{pos_word} {name} tested the market and returned to the {T}, signing #con_story_m#.",
        "The {T} brought back {pos_word} {name}, {age}, on #con_mid_m# after he reached free agency."],
    "con_lead_keep": [
        "The {T} re-signed {pos_word} {name}, {age}, to #con_story_m#.",
        "{pos_word} {name} is staying with the {T} on #con_story_m#.",
        "{name} won't reach free agency: the {pos_word} signed #con_mid_m# to stay with the {T}.",
        "The {T} and {pos_word} {name} agreed to #con_mid_m# before the market opened.",
        "The {T} kept one of their own, giving {pos_word} {name} #con_story_m#."],
    "con_lead_ext": [
        "The {T} signed {pos_word} {name}, {age}, to a {years_t} extension worth {total}. He's under contract through {through}.",
        "{pos_word} {name} agreed to a {years_t}, {total} extension with the {T} that runs through {through}.",
        ("A year before he could leave, {pos_word} {name} signed a {years_t} extension with the {T}: {total}, {gtd} of it guaranteed.",
         "gtd_ok early"),
        ("The {T} added {yrs_t} to {pos_word} {name_poss} contract at {apy} a year, with {gtd} guaranteed.", "gtd_ok"),
        "{pos_word} {name} is staying with the {T} through {through}: his new {years_t} extension averages {apy} a year."],
    "con_lead_tag": [
        "The {T} used the franchise tag on {pos_word} {name}, who will make {apy} in {season}, all of it guaranteed.",
        "{pos_word} {name} won't reach the open market: the {T} tagged him at {apy} for one year.",
        "The {T} placed the franchise tag on {pos_word} {name}. It pays him {apy} for {season}.",
        "Without a long contract in place, the {T} kept {pos_word} {name} with the franchise tag, worth {apy} this season."],
    "con_lead_long": [
        "{pos_word} {name}, tagged by the {T} in the spring, signed #con_mid_m# that replaces the tag.",
        "The {T} turned {pos_word} {name_poss} franchise tag into #con_story_m#.",
        "{pos_word} {name} and the {T} agreed to #con_mid_m#, so he won't play the season on the tag."],

    # ---- How he chose (only what the engine recorded) ---------------------------
    "con_how_fa": [
        ("The deal runs through {through}.", "multi"),
        ("He weighed offers from {n_t} teams.", "n_ok"), ("{n_t} teams made him an offer.", "n_ok"),
        ("He had offers from {n_t} teams, and the {over} finished second.", "n_ok over_ok"),
        ("The {over} were the other team he considered most.", "over_ok"),
        ("He chose the {Nick} over the {over}.", "over_ok"),
        ("He turned down more money elsewhere.", "less"),
        ("Another team offered more, but the {Nick} went {wl} last season and winning matters to him.", "less for_win"),
        ("The {Nick} went {wl} last season, and the chance to win helped sell him.", "for_win"),
        ("The {Nick} had a starting job to offer, and that helped.", "for_role"),
        ("It's the biggest contract of this free agency so far, by yearly money.", "top_all"),
        ("No {pos_word} has signed for more a year this offseason.", "top_pos")],
    "con_top": [
        "No {pos_word} has signed for more a year this offseason.",
        "It's the richest deal for {art} {pos_word} so far this offseason, by yearly money.",
        "At {apy} a year, it tops every deal signed by {art} {pos_word} this offseason so far."],
    "con_resume": [
        ("He was {honor}.", "honor_ok"), ("He was {honor}, with {line}.", "honor_ok line_ok"),
        ("He finished last season with {line}.", "line_ok"), ("His line last season: {line}.", "line_ok"),
        ("Last season he put up {line}.", "line_ok")],

    # ---- Lists ------------------------------------------------------------------
    "con_trackhead_keep": [
        "Before the market: the biggest deals to stay", "Who's staying put: {season}'s re-signings and extensions",
        "The {season} league year opens with a run of new deals", "Off the market: the stars who got paid to stay"],
    "con_track_keep": [
        "Teams re-signed {resign_t} and agreed to {ext_t} before free agency opened. The biggest, by yearly money:",
        "Before the market opened, teams re-signed {resign_t} and handed out {ext_t}. The top of the list:"],
    "con_trackhead_one": [
        "Free agency tracker: every big signing from day one", "Day one of free agency: who went where",
        "Free agency opens: the biggest signings", "The {season} free agency frenzy: day one's deals"],
    "con_track_one": [
        ("{players_t} signed as the market opened. The {T} handed out the most money, {spent} to {spent_n}. The biggest deals, by yearly money:",
         "several"),
        "{players_t} signed as the market opened, led by {name} and the {topN} at {apy} a year. The biggest deals:"],
    "con_trackhead_more": [
        "{when}: the signings", "Free agency tracker: {step}", ("{when}: {players_t} find teams", "many"),
        "The market keeps moving: {name} leads the latest signings", "Free agency update: {step}",
        ("{when}: {name} tops the list", "many"), "Latest signings: {name} to the {topN} and more"],
    "con_track_more": [
        "{players_t} signed. The top deal went to {name}, {apy} a year from the {topN}. The list:",
        ("{players_t} signed, and the {T} were the busiest spenders ({spent} to {spent_n}). The biggest deals:", "several many"),
        "{players_t} came off the board, led by {name}. The biggest deals:"],
    "con_tags_head": [
        "Franchise tags: the full {season} list", "Franchise tag tracker: {tags_t} kept off the market",
        "Tagged: {season}'s franchise players", "The {season} franchise tags are in"],
    "con_tags": [
        "{tags_t} got the franchise tag, one guaranteed year each. {name} of the {Nick} will make the most, {apy}:",
        "Teams used the franchise tag on {tags_t}. The biggest number belongs to {name} of the {Nick}, at {apy}:"],

    # ---- Fifth-year options -------------------------------------------------------
    "con_opthead_used": ["{city} picks up {L_poss} fifth-year option", "{Nick} exercise the option on {pos} {L}",
                         "{L_poss} option picked up: {amount} in {year}"],
    "con_opt_used": [
        "The {T} picked up the fifth-year option on {pos_word} {name}, worth {amount} in {year}.",
        ("{pos_word} {name}, a first-round pick in {draft}, is under contract through {year}: the {T} picked up his option at {amount}.",
         "drafted")],
    "con_opthead_declined": ["{city} declines {L_poss} fifth-year option", "{Nick} turn down the option on {pos} {L}",
                             "Contract year for {L}: {city} passes on his option"],
    "con_opt_declined": [
        "The {T} declined the fifth-year option on {pos_word} {name}. His rookie contract ends after the {season} season.",
        ("{pos_word} {name}, a first-round pick in {draft}, will play {season} on the last year of his deal: the {T} passed on his option.",
         "drafted")],
    "con_opts_head": ["Fifth-year options: who's in, who's out", "Fifth-year option tracker for {year}",
                      "First-rounders' options: {used_t} picked up, {out_t} declined"],

    # ---- Insiders -------------------------------------------------------------------
    "con_scoop_fa": [
        "#con_open# {pos} {name} to the {Nick}. #con_m#.", "{name} is signing with the {Nick}, #con_src#. #con_m#.",
        "The {T} are signing {pos} {name}, #con_src#: #con_m#.", "{pos} {name} has agreed to terms with the {T}. #con_m#.",
        "{name} has his new team: the {Nick}. #con_m#, #con_src#.", "{city} gets its {pos_word}. {name}, #con_m#.",
        "Free agent {pos} {name} is going to {city}: #con_m#.",
        ("The {Nick} are taking {pos} {name} from the {prev_Nick}. #con_m#, #con_src#.", "prev"),
        ("{name} is leaving {prev_city} for {city}, #con_src#: #con_m#.", "prev"),
        ("{n_t} teams wanted {name}. The {Nick} got him: #con_m#.", "n_ok"),
        ("{name} chose the {Nick} over the {over}, #con_src#. #con_m#.", "over_ok"),
        ("{name} left money on the table to join the {Nick}, #con_src#. He gets #con_m#.", "less"),
        ("Biggest deal of free agency so far: {pos} {name} to the {Nick}, #con_m#.", "top_all")],
    "con_scoop_back": [
        "{pos} {name} is going back to the {Nick}, #con_src#. #con_m#.", "#con_open# {name} returns to {city}. #con_m#.",
        "{name} looked around and picked home. Back with the {Nick}: #con_m#.",
        ("The {over} tried, but {name} is staying with the {Nick}. #con_m#.", "over_ok")],
    "con_scoop_keep": [
        "#con_open# {pos} {name} stays with the {Nick}. #con_m#.", "The {Nick} are bringing back {pos} {name}, #con_src#. #con_m#.",
        "{name} won't hit the market. New deal with the {Nick}: #con_m#.", "The {T} have re-signed {pos} {name}: #con_m#, #con_src#.",
        "Cross {pos} {name} off your free agent list. He's back with the {Nick}, #con_m#.",
        "{city} and {name} got it done before free agency. #con_m#."],
    "con_scoop_ext": [
        "#con_open# {pos} {name} and the {Nick} on an extension. #con_m#.", "The {T} are extending {pos} {name}, #con_src#. New money: #con_m#.",
        "Extension for {name} in {city}: #con_m#. He's signed through {through}.", "{name} gets paid. The {Nick} add #con_m# to his contract.",
        "{pos} {name} is staying in {city} through {through}, #con_src#. #con_m#.",
        "The {Nick} didn't wait on {name}. Extension done: #con_m#."],
    "con_scoop_tag": [
        "The {Nick} are using the franchise tag on {pos} {name}, #con_src#. He'll make {apy}.",
        "#con_open# {name} gets the franchise tag from the {Nick}. {apy} for {season}.",
        "Franchise tag for {pos} {name}. {apy}, fully guaranteed, and he stays with the {Nick}.",
        "No long-term deal yet, so the {T} have tagged {name} at {apy}.", "{name} is not hitting the market: tagged at {apy}, #con_src#."],
    "con_scoop_long": [
        "#con_open# {name} and the {Nick} on a long-term deal after the tag. #con_m#.",
        "No season on the tag for {pos} {name}. The {Nick} gave him #con_m#.",
        "The {T} and {name} turned his tag into a real contract: #con_m#, #con_src#."],

    # ---- Team accounts --------------------------------------------------------------
    "con_team_new": [
        "Welcome to {city}, {name}! {tag}", "We've signed {pos} {name}. {tag}", "New {pos_word} in the building. Welcome, {name}. {tag}",
        "{name} is officially with the {Nick}. {tag}", "Signed: {pos} {name}. {tag}", "{city}, meet {name}. {tag}",
        ("Signed through {through}: {pos} {name}. {tag}", "multi"), "Pen, meet paper. {name} is ours. {tag}",
        "Hang up the nameplate: {LAST}. {tag}", "You asked for {art} {pos_word}. Here's {name}. {tag}",
        ("From {prev_city} to {city}. Welcome, {name}! {tag}", "prev"), "Jersey's ready, {last}. {tag}",
        "It's official. {pos} {name} is joining us. {tag}", ("{line} last season. Now he does it here. Welcome, {name}. {tag}", "line_ok"),
        "Somebody show {name} where the good food is. Welcome to {city}! {tag}"],
    "con_team_stay": [
        "He's staying. {name}. {tag}", ("{name}, {city}, through {through}. {tag}", "multi"), "Run it back, {last}. {tag}",
        "We've re-upped with {pos} {name}. {tag}", "{city} is home for {name}. {tag}", "{LAST}. Still ours. {tag}",
        ("{yrs_more} of {name}. {tag}", "multi"), "Not going anywhere: {pos} {name}. {tag}", "Same jersey, new deal. {name} stays. {tag}",
        "Keep the locker, {last}. {tag}", "Good news, {city}: {name} is back. {tag}", "Some guys you don't let leave. {name}. {tag}"],

    # ---- Fans ------------------------------------------------------------------------
    "con_fan_new": [
        "{LAST}!!! Let's goooo", "{last} in {city} colors. I'm emotional.", "We got {last}. Book the parade.",
        "Finally, a real {pos_word}.", "{apy} a year for {last}? Worth every penny.", "Front office is COOKING. {last}!",
        "Ordering the {last} jersey right now.", "Told my whole family about {last}. They asked me to leave.",
        ("{prev_Nick} fans in shambles. Thanks for {last}.", "prev"), ("{last} picked US over the {over}. Us!", "over_ok"),
        ("{last} took LESS to come here. My guy.", "less"), ("{n_t} teams wanted {last} and he picked us.", "n_ok"),
        "{last} is exactly what we needed at {pos}.", "I did a lap around the living room for {last}.",
        "Say it with me: {pos} {name}, {Nick}."],
    "con_fan_stay": [
        "{last} STAYS. I can breathe.", "Pay the man. They paid the man. {last}!", "{total} for {last}? Cheap. Next question.",
        "Never doubted {last} was staying. (I doubted it.)", "Keep {last} forever please.", "{last} for life.",
        "Best move of the offseason is keeping {last}.", "No {last}, no season. Good job front office.",
        "I had nightmares about {last} in another uniform.", "{last} gets his money. Good for him, better for us.",
        "{pos} is handled. Thank you {last}."],
    "con_fan_worry": [
        "{apy} a year is a lot of {pos_word}.", ("{total} for {last}? I need to lie down.", "multi"),
        "I like {last}. I don't know if I like him {apy} a year.", ("{yrs_t} for a {age}-year-old. Okay. Okay!", "old multi"),
        "Who are we cutting to pay {last}?", ("{gtd} guaranteed. {last} better be great.", "gtd_ok"),
        "Love {last}. Scared of the cap. Both can be true.", "We'd better not regret this {last} deal in two years.",
        "So there goes the cap room. Nice to see you, {last}, I guess.", "{last} is good. Is he {apy} good? Asking for me.",
        "Cautiously happy about {last}. Mostly cautious."],
    "con_fan_lost": [
        "We let {last} walk. Cool. Cool cool cool.", "{last} to the {Nick}? I'm sick.", "Thanks for everything, {last}. This one stings.",
        "{apy} a year? Good luck with that, {city}.", "So who plays {pos} for us now?", "Couldn't match {total}? Really?",
        "{last} in a {Nick} uniform is going to hurt my eyes.", "Enjoy {last}, {city}. Take care of him.",
        "Wouldn't have paid {last} that either, to be honest.", "Fine. We didn't need {last}. (We needed {last}.)",
        "My {last} jersey is now a dust rag.", "Every year we lose a guy like {last}."],

    # ---- Players ----------------------------------------------------------------------
    "con_player_new": [
        "{city}, let's work. {tag}", ("Thank you {prev_city}. {city}, let's get it.", "prev"), "New city, same me. {tag}",
        "Signed. Blessed. Ready. {tag}", "{Nick} football. Can't wait.", ("{prev_city} will always be family. On to {city}.", "prev"),
        "Where's the best place to eat in {city}?", ("They believed in me. {city}, I got you.", "multi"),
        "Called my mom first. Then I called a realtor in {city}.", "Camp can't come soon enough. {tag}",
        ("Came here to win. {tag}", "for_win"), ("{over}, it was close. {city}, it's on.", "over_ok")],
    "con_player_stay": [
        "Not going anywhere. {tag}", "{city} is home. {tag}", "Same city, same goal. {tag}",
        ("{yrs_more}. Let's get one. {tag}", "multi"), "Told y'all I was staying. {tag}", "Grateful to the {Nick}. Now back to work.",
        "Why leave home? {tag}", "Unpacking the boxes I never should have packed. {tag}", "Signed it with a smile. {tag}"],
    "con_player_tag": [
        "Tagged. Okay. See you at camp.", "It's a business. I love {city}. Both true.", "One year at a time, I guess.",
        "Tag, I'm it.", "Can't a man get more than one year around here? {tag}", "Back in {city}. We'll talk again next spring."],

    # ---- The TV crowd ------------------------------------------------------------------
    "con_rex": [
        "#b_rex_open# {name} at {apy} a year is a BARGAIN. #b_rex#", "#b_rex_open# {city} just overpaid for {name}, and they'll know it by October. #b_rex#",
        "{total}. For {art} {pos_word}. Somebody check on the {Nick}. #b_rex#", "{name} makes the {Nick} a contender today. #b_rex#",
        ("#b_rex_open# the {over} are lucky {name} said no. #b_rex#", "over_ok"), "If {name} is worth {apy} a year, so am I. #b_rex#",
        ("#b_rex_open# the {prev_Nick} will regret letting {last} leave. #b_rex#", "prev"),
        "The {Nick} paid {apy} a year and won the week. #b_rex#"],
    "con_walt": [
        "{total} for {art} {pos_word}. I bought my house for less than his lunch money. #b_walt_tail#",
        "{name} signs for {apy} a year. In my day {art} {pos_word} sold insurance in the spring. #b_walt_tail#",
        "The {Nick} found {total} in the couch cushions for {name}. #b_walt_tail#",
        ("{name} got {gtd} guaranteed. Nobody ever guaranteed me anything. #b_walt_tail#", "gtd_ok"),
        "I have no objection to {name}. I have several to {apy} a year. #b_walt_tail#"],
    "con_meme": [
        "{name_poss} agent right now: *buys a boat* #b_meme_tail#", "{Nick} GM: \"we have to be careful with the cap.\" Also {Nick} GM: {total} for {last}. #b_meme_tail#",
        "{apy} a year. {last} is about to tip 40%. #b_meme_tail#", "My bank account vs. {last_poss} bank account. Not a fair fight. #b_meme_tail#",
        "{last} signing that contract with the good pen. #b_meme_tail#",
        "POV: you are {last} and someone just said {total} out loud. #b_meme_tail#"],
    "con_stat": [
        ("{pos} {name}: {line} last season. Now {apy} a year in {city}.", "line_ok"),
        ("{apy} a year makes {name} the best-paid {pos_word} signed this offseason so far.", "top_pos"),
        ("{name_poss} deal by the numbers: {yrs_t}, {total}, {gtd} guaranteed.", "gtd_ok"),
        ("{name}, {age}, will average {apy} a season with the {Nick}.", "multi"),
        ("{name}, {age}, will make {total} on a one-year deal with the {Nick}.", "one !is_tag"),
        ("The franchise tag pays {name} {apy} this season, every dollar guaranteed.", "is_tag"),
        ("Last season paid off for {name}: {line}, then {total}.", "line_ok multi"),
        ("{name} was {honor}. His new average: {apy} a year.", "honor_ok multi")],
    "con_bigt": [
        "{apy} a year for a big fella. I love this sport. #b_bigt_tail#", "Pay the trenches. The {Nick} get it with {name}. #b_bigt_tail#",
        "{name} at {apy} a year. Where was this money when I played? #b_bigt_tail#", "You win up front. {city} just got {name}. #b_bigt_tail#",
        "{last} got {total}. Every lineman in the league just stood up straighter. #b_bigt_tail#"],
    "con_celeb": [
        "{last} TO THE {NICK}!!! #b_celeb_yell#", "#b_celeb_yell# {name} is a {city} guy now", "{last}, front row tickets to my next show are yours. {tag}",
        "somebody tell me {name} is real. {tag}", "{name} and the {Nick}. I'm canceling my plans for the fall. {tag}", "Dinner is on me, {last}. {tag}"],
}
