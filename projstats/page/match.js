// Fuzzy matching of typed text against names. Every typed word must match some
// word of a name: the whole word, its start, part of it, or with a few typos.
// Case and accents are ignored.

PS.match = (() => {
  // The words of a text: lowercase, without accents, split at anything that is
  // not a letter or digit.
  function words(text) {
    return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase()
      .split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  }

  // Typos allowed in a typed word of this length.
  const allowedEdits = length => (length <= 2 ? 0 : length <= 5 ? 1 : 2);

  // Fewest single-letter changes that turn a into b: add, drop, replace, or swap
  // two neighbors.
  function edits(a, b) {
    const d = Array.from({length: a.length + 1}, (_, i) => [i]);
    for (let j = 1; j <= b.length; j++) d[0][j] = j;
    for (let i = 1; i <= a.length; i++) {
      for (let j = 1; j <= b.length; j++) {
        d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
          d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
        }
      }
    }
    return d[a.length][b.length];
  }

  // 0 whole word, 1 start, 2 inside, 3 or 4 for one or two typos, or null.
  function wordScore(typed, word) {
    if (word === typed) return 0;
    if (word.startsWith(typed)) return 1;
    if (word.includes(typed)) return 2;
    const max = allowedEdits(typed.length);
    if (Math.abs(typed.length - word.length) > max) return null;
    const n = edits(typed, word);
    return n <= max ? 2 + n : null;
  }

  // How well typed words match a list of words, lower is better, or null when
  // some typed word matches none of them.
  function score(typedWords, targetWords) {
    if (!typedWords.length) return null;
    let sum = 0;
    for (const typed of typedWords) {
      const scores = targetWords.map(word => wordScore(typed, word)).filter(s => s !== null);
      if (!scores.length) return null;
      sum += Math.min(...scores);
    }
    return sum;
  }

  // The items ({name, aliases?, count}) that match `query`, best first. Ties go
  // to the larger count, then A to Z by name.
  function rank(query, items) {
    const typed = words(query);
    return items
      .map(item => ({item, score: score(typed, [item.name, ...(item.aliases || [])].flatMap(words))}))
      .filter(x => x.score !== null)
      .sort((a, b) => a.score - b.score || b.item.count - a.item.count || a.item.name.localeCompare(b.item.name))
      .map(x => x.item);
  }

  return {words, score: (query, texts) => score(words(query), texts.flatMap(words)), rank};
})();
