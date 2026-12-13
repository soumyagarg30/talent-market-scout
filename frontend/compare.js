// Keep decisions and missing data separate. No rounding before comparisons.
function measure(rows, settings) {
  const groups = { yes: [], no: [], unknown: [] },
    factors = {};
  for (const row of rows) {
    const checks = {};
    if (settings.budget !== null)
      checks.Pay = row.pay == null ? null : row.pay <= settings.budget;
    if (settings.level)
      checks.Seniority =
        !row.level || row.level === "unknown"
          ? null
          : row.level === settings.level;
    if (settings.location)
      checks.Location = row.location
        ? row.location === settings.location
        : null;
    if (settings.mode)
      checks["Work mode"] =
        row.mode === "Unknown" ? null : settings.mode === row.mode;
    for (const skill of settings.skills)
      checks["Skill · " + skill] = row.skills.length
        ? row.skills.includes(skill)
        : null;
    for (const [key, value] of Object.entries(checks)) {
      const f = (factors[key] ??= { yes: 0, known: 0 });
      if (value !== null) f.known++;
      if (value) f.yes++;
    }
    const flags = Object.values(checks);
    const group = flags.includes(false)
      ? "no"
      : flags.includes(null)
        ? "unknown"
        : "yes";
    groups[group].push(row.id);
  }
  return {
    ...groups,
    factors,
    rate: rows.length ? (100 * groups.yes.length) / rows.length : null,
  };
}
