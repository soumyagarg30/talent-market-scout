"""Resolve title evidence separately from skill extraction."""

import re

LEVEL = r"(?:(?:sr|jr)\.?|senior|junior|lead|principal|staff) "


def resolve(item, row, role):
    """Keep the extractor's original vote for reproducible offline review."""
    title = " ".join(row["title"].casefold().split())
    target = " ".join(role.casefold().split())
    description = " ".join((row.get("description") or "").casefold().split())
    vote = item.setdefault("extractor_relevant", item["relevant"])
    item.update(relevant=vote, relevance_reason="extractor")
    if not target:
        return
    pattern = f"(?:{LEVEL})?" + re.escape(target)
    exact = re.fullmatch(pattern, title)
    # Do not promote keyword-only matches, e.g. a recruiter for another role.
    if not exact:
        # A listing can mention the field while explicitly hiring a different
        # occupation. Require corroboration in the duties before accepting it.
        if (
            vote
            and target == "data scientist"
            and re.search(
                r"\b(?:engineer(?:ing)?|analyst|developer|recruiter)\b", title
            )
            and re.search(
                r"\b(?:we are|we[’']re) (?:hiring|seeking|looking for)\b", description
            )
            and not re.search(
                r"\b(?:data scien(?:ce|tists?)|statistical model(?:s|ling|ing)?|predictive model(?:s|ling|ing)?|machine learning|train(?:ing)? models)\b",
                title + " " + description,
            )
        ):
            item.update(
                relevant=False,
                relevance_reason="different occupation without data science duties",
            )
            return
        if (
            item["method"] == "literal"
            and re.search(
                r"\b(?:recruiter|trainer|instructor|course|bootcamp)\b", title
            )
            and not re.search(r"\b(?:recruiter|trainer|instructor)\b", target)
        ):
            item.update(relevant=False, relevance_reason="different title")
        return

    conflict = None
    if re.search(
        r"^(?:an? |this |our )?(?:online |free )*(?:training course|course|bootcamp|certification program)\b"
        r"|\b(?:enroll? (?:now|today|in our)|not a job (?:offer|posting|opening)|no (?:openings|vacancies))\b",
        description,
    ):
        conflict = "course or non-vacancy"
    elif (
        re.search(
            r"\b(?:ai trainer|train (?:generative )?ai models|evaluate ai responses)\b",
            description,
        )
        and "ai trainer" not in target
    ):
        conflict = "AI training task"
    else:
        other = re.search(
            r"\b(?:job title|position title|(?<!your )(?<!the )role|position)\s*:\s*|\b(?:we are|we[’']re) (?:hiring|seeking|looking for) (?:an? )?",
            description,
        )
        if other:
            opening = description[other.end() :].lstrip(" :-")
            # Allow descriptive prefixes but never look into later sentences.
            opening = re.sub(r"\b(sr|jr)\. ", r"\1 ", opening)
            phrase = re.split(
                r"[,;!?]|\. | \b(?:with|to|for|and|who)\b ", opening, maxsplit=1
            )[0]
            same = re.search(
                r"(?<![\w+#])" + re.escape(target) + r"(?![\w+#])", phrase[:90]
            )
            explicit = other.group().strip().endswith(":")
            duties = re.match(
                r"(?:you |responsible |to |develop |manage |work |support |analy[sz]e )",
                opening,
            )
            if (
                not same
                and not duties
                and (explicit or not vote or item["method"] == "literal")
            ):
                conflict = "possible conflicting role"
    if conflict:
        item.update(relevant=False, relevance_reason=conflict)
    elif not vote:
        item.update(
            relevant=True, relevance_reason="title match despite extractor rejection"
        )
    elif item["method"] == "literal":
        item["relevance_reason"] = "title match"
