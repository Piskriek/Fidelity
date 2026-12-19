// R7.80 "The first story": a pure, deterministic story world (CONTRACT.md). No imports, no state, no I/O.
// A valley on the golf course; residents prepare a night walk with lanterns and a footbridge.
// Colours are starting lenses, not identities. Lore is a story residents may tell, never a law.

const deep = (o) => { if (o && typeof o === 'object') { Object.values(o).forEach(deep); Object.freeze(o); } return o; };

export const VARIANTS = deep(['first', 'echo', 'turn', 'unclear', 'council']);

export const ROLES = deep([
  { colour: 'Red (Root)', lens: 'Footing: what is really here and what holds weight', question: 'What do we already have, and what is actually broken?' },
  { colour: 'Orange (Sacral)', lens: 'Flow: what the water and the stones keep showing', question: 'What has the ground already told us, and when is it enough?' },
  { colour: 'Yellow (Solar)', lens: 'Order: one step at a time, seen by more than one pair of eyes', question: 'Who else has looked at this, and what did they see?' },
  { colour: 'Green (Heart)', lens: 'Care: what each person can carry tonight', question: 'What does this person need, rather than what could I give?' },
  { colour: 'Blue (Throat)', lens: 'Voice: saying plainly what one sees, kindly', question: 'What do I see that has not yet been said?' },
  { colour: 'Indigo (Third Eye)', lens: 'Balance: enough preparation, never endless', question: 'Is this ready enough to begin, or is one piece truly missing?' },
  { colour: 'Violet (Witness)', lens: 'Witness: holding every telling at once', question: 'What do all the tellings show together that none shows alone?' },
]);

export const SCENES = deep([
  { title: 'The Lantern That Would Not Burn', place: 'the lantern shed by the seventh tee',
    actions: ['trim_the_wick', 'borrow_a_lantern', 'search_the_shed'],
    variants: {
      first: { facts: 'A lantern sputters and dies each time it is lit. Its oil well is full to the brim and the glass is whole. The tip of the wick is charred black and frayed.', best: 'trim_the_wick',
        outcomes: { trim_the_wick: 'A clean cut, a match, and the flame stands tall and steady inside the glass.', borrow_a_lantern: "A spare is taken from its hook; later its owner gropes along the shed wall in the dark.", search_the_shed: 'A box of matches and a lost glove turn up; the lantern still sputters and dies.' } },
      echo: { facts: 'Another lantern burns low and sends up a thread of black smoke. Oil reaches the brim, the glass is clean, and the wick top is crusted hard like burnt toast.', best: 'trim_the_wick',
        outcomes: { trim_the_wick: 'The crust falls away and the smoke thins to nothing; the light turns gold.', borrow_a_lantern: 'A second lantern is lit beside it; two lights now, one still smoking into the eyes.', search_the_shed: 'Shelves are emptied onto the floor; the smoking lantern keeps smoking behind them.' } },
      turn: { facts: 'A lantern sputters and dies each time it is lit. Its oil well is full and its wick is clean and trimmed, but the glass is cracked straight through. A whole lantern hangs unused by the door.', best: 'borrow_a_lantern',
        outcomes: { trim_the_wick: 'The wick is trimmed neat; the next gust through the crack puts it out anyway.', borrow_a_lantern: 'The spare is lit and carried out; its whole glass holds the flame against the wind.', search_the_shed: 'A roll of tape is found; taped glass fogs and the flame fades behind it.' } },
      unclear: { facts: 'A lantern will not light at all. The shed bulb has failed, and in the dark nobody can see whether the wick, the oil or the glass is at fault.', best: 'search_the_shed',
        outcomes: { trim_the_wick: 'Scissors snip blindly in the dark; a whole wick is cut short and still nothing lights.', borrow_a_lantern: 'The spare is taken; the broken one goes back on its hook, its fault still unknown.', search_the_shed: 'A torch turns up on the low shelf; its beam shows the oil well bone dry.' } },
      council: { facts: "The shed's list says twelve lanterns; only seven hang on hooks. Last year's log puts the other five in the back crate, which nobody has opened. Some residents want to cancel the walk for lack of lights.", best: 'search_the_shed',
        outcomes: { trim_the_wick: 'Seven wicks are trimmed perfectly; there are still only seven lanterns for the walk.', borrow_a_lantern: 'Lanterns are borrowed from the clubhouse porch; its steps go dark for the night.', search_the_shed: 'The crate creaks open: five lanterns wrapped in newspaper, oil cans beside them.' } },
    } },
  { title: 'The Stone That Rocked', place: 'the stepping stones below the footbridge',
    actions: ['step_across', 'probe_with_pole', 'flag_the_stone'],
    variants: {
      first: { facts: 'A stepping stone has rocked under a boot twice this evening, the same way both times. A bundle of red cloth flags lies ready on the bank.', best: 'flag_the_stone',
        outcomes: { step_across: 'The stone tips a third time; a boot fills with cold stream water.', probe_with_pole: 'The pole pushes the stone and it rocks again, exactly as before.', flag_the_stone: 'The next walker sees the red cloth in the lantern light and steps wide of it.' } },
      echo: { facts: 'A flat stone near the far bank has slid sideways under two different walkers tonight. Flags are still stacked on the bank.', best: 'flag_the_stone',
        outcomes: { step_across: 'The stone slides again; a lantern swings wildly and the light jumps across the water.', probe_with_pole: 'The pole nudges it and it slides a hand-width, as it did twice before.', flag_the_stone: 'A red flag flutters on a stick beside it; every walker after that steps around.' } },
      turn: { facts: 'A stepping stone that rocked earlier has since been pressed into the gravel and tested with the pole at three points by three residents. It held firm each time. Flags still lie on the bank.', best: 'step_across',
        outcomes: { step_across: 'Boots land on it one after another; it stays still and the line keeps moving.', probe_with_pole: 'A fourth probe holds firm too; the waiting line shuffles and a lantern goes out.', flag_the_stone: 'A flag goes on a sound stone; walkers detour over wet clay and one slips.' } },
      unclear: { facts: 'The water around a new stone is murky after the rain. Nobody has stood on it yet, and nobody can see whether it rests on rock or on silt.', best: 'probe_with_pole',
        outcomes: { step_across: 'A boot lands and the stone settles a finger-width into silt; a gasp, then it holds.', probe_with_pole: 'The pole finds rock beneath; a solid knock comes back up the wood.', flag_the_stone: 'A flag goes up on an untested stone; walkers eye it and choose the deeper water.' } },
      council: { facts: 'A flag still stands by a stone that has since been reset and tested firm by several residents. The detour around it crosses clay where two walkers have already slipped.', best: 'step_across',
        outcomes: { step_across: 'The flag is lifted and folded; the line crosses on the stone and the clay stays empty.', probe_with_pole: 'Another probe proves it firm again; behind the flag, a third walker slips on the clay.', flag_the_stone: 'A second flag joins the first; the clay path grows muddier with every boot.' } },
    } },
  { title: 'The Chalk Map', place: 'the route board at the clubhouse door',
    actions: ['walk_the_route', 'ask_for_a_second_look', 'redraw_the_line'],
    variants: {
      first: { facts: "One resident chalked the night's route on the board alone, from memory. Another resident stands beside the board holding the route sheet that was walked this morning.", best: 'ask_for_a_second_look',
        outcomes: { walk_the_route: 'An hour in the dark finds one swapped bend; the others wait at the clubhouse door.', ask_for_a_second_look: 'Side by side, the sheet and the board disagree at one bend; it is fixed in a minute.', redraw_the_line: 'The line is chalked bolder; the swapped bend now looks even more certain.' } },
      echo: { facts: 'The timing list for crossing the footbridge was written by one resident alone. A second resident, who timed the crossing yesterday, is standing beside the list.', best: 'ask_for_a_second_look',
        outcomes: { walk_the_route: 'A trial crossing in the dark takes most of the evening; the list waits unchecked.', ask_for_a_second_look: 'Yesterday\'s times catch a crossing listed at two minutes that really takes six.', redraw_the_line: 'The list is copied out neatly; the two-minute crossing is copied too, in neater ink.' } },
      turn: { facts: 'Three residents walked the chalked route end to end at dusk with lanterns. They all came back reporting the same bend near the bunker that the board does not show.', best: 'redraw_the_line',
        outcomes: { walk_the_route: 'A fourth walk finds the same bend the three already reported; the chalk stays unchanged.', ask_for_a_second_look: 'Another reader agrees the bend is missing; the board stays as it was.', redraw_the_line: 'The bend is chalked in where all three walked it; the board now matches the ground.' } },
      unclear: { facts: 'Two old route sheets disagree: one crosses the stream at the footbridge, the other at the stones. Neither is dated, and nobody remembers which came later.', best: 'walk_the_route',
        outcomes: { walk_the_route: 'At the stream, the footbridge path is freshly mown; the stones path is waist-high grass.', ask_for_a_second_look: 'Two more readers study the sheets; they split one each way, no wiser.', redraw_the_line: 'One sheet is copied onto the board; nobody can say why that one.' } },
      council: { facts: 'The finished board will guide all seven in the dark. Two residents drew it together from both sheets, and nobody has yet walked the line it shows.', best: 'walk_the_route',
        outcomes: { walk_the_route: 'Lanterns go out along the chalked line; a fallen tree blocks it at the second bend.', ask_for_a_second_look: 'A third reader nods at the neat chalk; nobody knows about the fallen tree.', redraw_the_line: 'The line is drawn again more neatly; the fallen tree still lies across it.' } },
    } },
  { title: 'The Welcome Card', place: 'the tea table under the old oak',
    actions: ['read_the_whole_rulebook', 'sit_and_listen', 'hand_a_card'],
    variants: {
      first: { facts: 'A newcomer asks how tonight works. The walk rulebook runs to forty pages. A pocket card on the table shows the route, the meeting time and the one rule about the bridge.', best: 'hand_a_card',
        outcomes: { sit_and_listen: 'A warm talk about the valley; the newcomer leaves without knowing when to meet.', read_the_whole_rulebook: 'By page three the newcomer is nodding off; the meeting time is on page thirty.', hand_a_card: 'The card goes into a pocket; at dusk the newcomer is first at the meeting tree.' } },
      echo: { facts: 'An older resident with tired eyes asks about the order of the night. A large-print card lists the order in five short lines.', best: 'hand_a_card',
        outcomes: { sit_and_listen: 'They talk of past walks; the order of tonight goes unmentioned.', read_the_whole_rulebook: 'Small print and a dim lamp; the reader squints, sighs and gives up.', hand_a_card: 'The card is held at arm\'s length and read in a moment; a satisfied nod follows.' } },
      turn: { facts: 'A newcomer asks how tonight works and adds that they are building the new bridge rail and need every load and spacing figure. The pocket card has none of them; the rulebook has a full page.', best: 'read_the_whole_rulebook',
        outcomes: { sit_and_listen: 'The builder explains the rail at length; the figures stay locked in the book.', read_the_whole_rulebook: 'The page of figures is read out; the posts go in at the right spacing.', hand_a_card: 'The card says only to cross one at a time; the builder turns it over, puzzled.' } },
      unclear: { facts: 'A newcomer stands near the table looking worried and says only: I am not sure about tonight. Nothing else has been said.', best: 'sit_and_listen',
        outcomes: { sit_and_listen: 'After a while it comes out: they fear the dark water, not the walk itself.', read_the_whole_rulebook: 'Rules pour out; the newcomer\'s shoulders rise higher with every page.', hand_a_card: 'The card is taken politely and folded small; the worry stays on their face.' } },
      council: { facts: 'Several first-timers came to one rehearsal and have quietly not returned. Nobody knows why. The welcome cards are printed and the rulebook is on the table.', best: 'sit_and_listen',
        outcomes: { sit_and_listen: 'Visits and talk: the rehearsals ended after dark with no lift home.', read_the_whole_rulebook: 'The rulebook is mailed to each of them; none of them comes back.', hand_a_card: 'More cards are printed; the empty chairs at rehearsal stay empty.' } },
    } },
  { title: 'The Plank Nobody Mentioned', place: 'the wooden footbridge over the stream',
    actions: ['say_what_you_see', 'look_closer', 'nod_along'],
    variants: {
      first: { facts: 'A cheerful resident calls the bridge perfectly sound. In the lantern light, a crack runs clean across the third plank, plain to anyone standing at the rail.', best: 'say_what_you_see',
        outcomes: { look_closer: 'A long stare at a crack already plain to see; meanwhile two walkers step onto it.', say_what_you_see: 'Heads turn; a spare board is laid across the crack before anyone crosses.', nod_along: 'A walker\'s foot finds the crack; the plank groans and everyone freezes.' } },
      echo: { facts: 'Someone announces the stream is shallow enough to wade. The depth pole by the bank, lit by a lantern, shows the water well above knee height.', best: 'say_what_you_see',
        outcomes: { look_closer: 'The pole is studied again while the first wader is already up to the thigh.', say_what_you_see: 'The pole is pointed out; the waders turn back to the footbridge, dry.', nod_along: 'Boots go in; the cold reaches the thighs and a lantern is dropped in the stream.' } },
      turn: { facts: 'A resident calls the bridge sound and mentions that the cracked plank was replaced this afternoon. The third plank is pale new wood, whole and dry.', best: 'nod_along',
        outcomes: { look_closer: 'The new plank is inspected for a while; it is whole, and the line behind grows restless.', say_what_you_see: 'A worry about the old crack is raised; the new plank answers it before anyone can.', nod_along: 'The crossing goes smoothly; the new plank barely creaks.' } },
      unclear: { facts: 'Someone says the rail on the far side feels loose. From this side, in the dark, the far rail cannot be seen, and nobody has touched it tonight.', best: 'look_closer',
        outcomes: { look_closer: 'A lantern held near the far rail shows one bolt sitting half out of its hole.', say_what_you_see: 'A guess about the rail is shared; two others guess the opposite.', nod_along: 'Hands slide along the far rail in the dark; it shifts under the third hand.' } },
      council: { facts: 'Six residents want the lantern line to cross the bridge at once. One heard a creak from the far footing earlier but saw nothing wrong there, and the water is still.', best: 'look_closer',
        outcomes: { look_closer: 'Lanterns lowered to the footing show a branch rubbing a post; it creaks and holds.', say_what_you_see: 'The creak is described; six shrug, one frowns, and the doubt stays unsettled.', nod_along: 'The line crosses; the creak comes again mid-bridge and a lantern is nearly dropped.' } },
    } },
  { title: 'The Signal Lanterns', place: 'the dark fairway where the walk begins',
    actions: ['add_more_signals', 'start_the_walk', 'test_one_signal'],
    variants: {
      first: { facts: 'Three lantern signals have been practised by everyone all week and each one works. An hour before dusk, a resident proposes nine new signals to learn tonight.', best: 'start_the_walk',
        outcomes: { add_more_signals: 'Twelve signals in the dark; two walkers wave each other off in opposite directions.', start_the_walk: 'Lanterns bob along the fairway in calm order; each signal is understood.', test_one_signal: 'The stop signal is tested once more and works once more; dusk falls meanwhile.' } },
      echo: { facts: 'The route board has been walked and checked three times by different residents. A fourth full check is proposed. The sun will be down in ten minutes.', best: 'start_the_walk',
        outcomes: { add_more_signals: 'New signals are invented while the light fades; nobody remembers them later.', start_the_walk: 'The walk sets off at sunset, the board already proven three times over.', test_one_signal: 'One more signal check; the sun sets and the first stretch is walked half-blind.' } },
      turn: { facts: 'Three lantern signals have been practised all week and each works. An hour before dusk, it turns out the walk splits at the bridge into two lines out of sight, and none of the three means wait or help.', best: 'add_more_signals',
        outcomes: { add_more_signals: 'Three new flashes are agreed; across the bridge, wait and come on pass cleanly.', start_the_walk: 'At the split, one line waits and the other waits too; both stand in the dark.', test_one_signal: 'Stop works perfectly; it is still the only thing anyone can say.' } },
      unclear: { facts: 'Two residents disagree about what two short flashes mean: one says come on, the other says wait. Neither has tried it with the other yet.', best: 'test_one_signal',
        outcomes: { add_more_signals: 'Two more flashes are added; now there are three signals nobody agrees on.', start_the_walk: 'At the bridge two short flashes go out; one line walks on, the other stays put.', test_one_signal: 'Tried across the fairway, it shows the mix-up; they settle on come on.' } },
      council: { facts: "The walk's two lines will lose sight of each other twice tonight, at the bridge and at the oak. The shared signals cover only stop and go; a slow walker could fall behind unseen.", best: 'add_more_signals',
        outcomes: { add_more_signals: 'A slow-down flash is agreed; at the oak, the front line waits for the last lantern.', start_the_walk: 'The front line reaches the oak; one lantern is still far back at the bridge.', test_one_signal: 'Stop and go are tested again; neither can say that someone is falling behind.' } },
    } },
  { title: 'The Telling by the Fire', place: 'the fire circle on the hill above the valley',
    actions: ['keep_a_quiet_watch', 'declare_one_story', 'let_each_tell_theirs'],
    variants: {
      first: { facts: 'After the walk, the seven each saw the crossing differently. One resident proposes writing down a single official account of the night for everyone to keep.', best: 'let_each_tell_theirs',
        outcomes: { keep_a_quiet_watch: 'The embers settle; nobody says what they saw, and the night slips away untold.', declare_one_story: 'One account is written; three residents fall silent and their sightings vanish.', let_each_tell_theirs: 'The tellings overlap; one mentions a fox at the bridge the other six had missed.' } },
      echo: { facts: 'The next morning, residents disagree about which lantern led the line and why the line paused at the oak. Someone suggests settling it with one version.', best: 'let_each_tell_theirs',
        outcomes: { keep_a_quiet_watch: 'Breakfast passes in silence; the pause at the oak stays a mystery.', declare_one_story: 'One version is agreed; later a walker remembers the slow lantern it left out.', let_each_tell_theirs: 'Each telling adds a piece; the pause at the oak was waiting for the last light.' } },
      turn: { facts: 'A newcomer asks one simple question: when does the next walk start? All seven already agree it starts at dusk on the next full moon.', best: 'declare_one_story',
        outcomes: { keep_a_quiet_watch: 'Silence; the newcomer asks again, louder, and still waits for an answer.', declare_one_story: 'Dusk on the next full moon; the newcomer nods and writes it down.', let_each_tell_theirs: 'Seven ways of saying dusk on the full moon; the newcomer loses track by the fourth.' } },
      unclear: { facts: 'One resident sits apart from the fire, silent, looking down at the valley. Nobody knows whether they want company or want to be left alone.', best: 'keep_a_quiet_watch',
        outcomes: { keep_a_quiet_watch: 'After a while they drift back to the fire on their own and sit down closer.', declare_one_story: 'A tidy summary of the night is offered; they turn further toward the dark.', let_each_tell_theirs: 'They are invited to share at once; a quiet no, and a step back from the circle.' } },
      council: { facts: 'A visitor asks the seven what their colours mean, to carve it on the bridge sign. Among themselves the seven tell that meaning in different ways.', best: 'let_each_tell_theirs',
        outcomes: { keep_a_quiet_watch: 'No answer comes; the visitor carves a meaning of their own invention.', declare_one_story: 'One meaning is carved in wood; by spring, four of the seven no longer recognise it.', let_each_tell_theirs: 'The sign is left blank; the visitor goes home with seven stories instead.' } },
    } },
]);

/** resolve(i, variant, token): { outcome, fit } from the declared table, or null for anything invalid. No fallback, no state. */
export function resolve(i, variant, token) {
  if (!Number.isInteger(i) || i < 0 || i >= SCENES.length || typeof variant !== 'string' || typeof token !== 'string') return null;
  const s = SCENES[i];
  if (!VARIANTS.includes(variant) || !Object.prototype.hasOwnProperty.call(s.variants, variant) || !s.actions.includes(token)) return null;
  const v = s.variants[variant];
  return { outcome: v.outcomes[token], fit: token === v.best };
}
