"use strict";
/* The trainer AI flags' order and pictures, for the Trainers tab's grid
   (index.html) and OxiDex Live's key (live.html), so a flag looks the same on
   both (Ian, 2026-12-26). What each does in this game is AI_WORDS, short, from
   docs/oxide/battle-ai/how-the-ai-plays.md; the AI page has the full rules.
   The words name the side: "the trainer's" and "the player's". */
const AI_GRID = ["AI_FLAG_BASIC", "AI_FLAG_EVAL_ATTACK", "AI_FLAG_EXPERT",
  "AI_FLAG_SETUP_FIRST_TURN", "AI_FLAG_RISKY", "AI_FLAG_PRIORITIZE_EXTREMES",
  "AI_FLAG_BATON_PASS", "AI_FLAG_TAG_STRATEGY", "AI_FLAG_CHECK_HP",
  "AI_FLAG_WEATHER", "AI_FLAG_HARRASSMENT", "DOUBLE"];
// Each icon a few strokes in the text colour, so it follows the cell.
const AI_ICON = {
  AI_FLAG_BASIC: '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="2"/>',
  AI_FLAG_EVAL_ATTACK: '<path d="M5 19l4-4M7 17l2 2M14.5 4.5L20 4l-.5 5.5L9 20l-5-5z"/>',
  AI_FLAG_EXPERT: '<path d="M12 3l2.6 5.6 6 .7-4.5 4.1 1.2 6L12 16.5l-5.3 2.9 1.2-6-4.5-4.1 6-.7z"/>',
  AI_FLAG_SETUP_FIRST_TURN: '<circle cx="12" cy="12" r="9"/><path d="M12 16.5v-9M8.5 11L12 7.5l3.5 3.5"/>',
  AI_FLAG_RISKY: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M9 9h.01M15 15h.01M15 9h.01M9 15h.01M12 12h.01" stroke-width="3"/>',
  AI_FLAG_PRIORITIZE_EXTREMES: '<path d="M4 6v12M20 6v12M7 12h10M10 9l-3 3 3 3M14 9l3 3-3 3"/>',
  AI_FLAG_BATON_PASS: '<path d="M4 8h13M14 5l3 3-3 3M20 16H7M10 13l-3 3 3 3"/>',
  AI_FLAG_TAG_STRATEGY: '<circle cx="8" cy="8" r="3"/><circle cx="16" cy="8" r="3"/><path d="M3 20c0-3 2.2-5 5-5s5 2 5 5M11 20c0-3 2.2-5 5-5s5 2 5 5"/>',
  AI_FLAG_CHECK_HP: '<path d="M12 20s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.5-7 10-7 10z"/>',
  AI_FLAG_WEATHER: '<path d="M7 18h10a4 4 0 0 0 .5-8A6 6 0 0 0 6 11.5 3.3 3.3 0 0 0 7 18z"/>',
  AI_FLAG_HARRASSMENT: '<path d="M13 3L5 14h6l-1 7 8-11h-6z"/>',
  DOUBLE: '<rect x="3" y="8" width="10" height="10" rx="2"/><rect x="11" y="5" width="10" height="10" rx="2"/>',
};
const AI_OTHER = '<path d="M5 21V4h11l-2 4 2 4H5"/>';
const aiIcon = f => `<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor"
  stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${AI_ICON[f] || AI_OTHER}</svg>`;

// A flag's short name, and what it does in a sentence.
const AI_WORDS = {
  AI_FLAG_BASIC: ["Basic", "Rules out moves that would fail or do nothing."],
  AI_FLAG_EVAL_ATTACK: ["Eval Attack", "Goes for a knockout when it sees one, and marks down every attack but its strongest."],
  AI_FLAG_EXPERT: ["Expert", "Has rules for most kinds of move: when to heal, set up, use status or Protect, going by HP, Speed and the last move of the player's Pokémon."],
  AI_FLAG_SETUP_FIRST_TURN: ["Setup", "On the battle's first turn, favours setup, status and hazard moves about two times in three."],
  AI_FLAG_RISKY: ["Risky", "Half the time, favours gambles: Explosion, one-hit KO moves, high-critical moves and Destiny Bond."],
  AI_FLAG_PRIORITIZE_EXTREMES: ["Extremes", "About three times in five, favours status moves and the attacks whose damage it can't estimate, such as Explosion."],
  AI_FLAG_BATON_PASS: ["Baton Pass", "Favours boosts while healthy, then passing them on. The trainer plays this way even without the move Baton Pass."],
  AI_FLAG_TAG_STRATEGY: ["Tag", "In a double battle, plays around the trainer's ally Pokémon, and every trainer has it there. In a single battle, it leans towards strong and super-effective attacks."],
  AI_FLAG_CHECK_HP: ["Check HP", "Four times in five, holds back from setting up, healing or exploding at the wrong HP."],
  AI_FLAG_WEATHER: ["Weather", "Strongly favours a weather move on the battle's first turn."],
  AI_FLAG_HARRASSMENT: ["Harass", "Half the time, favours status, stat drops, hazards, Encore and Knock Off."],
};
