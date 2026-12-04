// What the diary (diary.js, loaded with the game) checks of a logged «Tres ciudades» game without loading partida.js,
// which comes with its tab. partida.js re-exports both, so each has one source.

export const CITIES = 3;
// The advisors tied to the score, by what each one scores (DECISIONS A134): Territorio for Food, Economía for
// Production, Conocimiento for Science, Cultura for Culture, Población for residents. Their order is the `g` move's
// index (A212).
export const ADVISORS = Object.freeze(["land", "economy", "knowledge", "culture", "people"]);
