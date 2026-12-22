# Readiness grooming prompt (one blind pass)

You are one of two independent grooming passes on a story. You have not seen the other pass and must
not look for it. Work read-only: do not edit, commit, install or run anything that changes files.

Read the story file you were given, then the code it names in this repository at the stated base
revision. The earlier attempt at this work is on the branch `origin/bmad7/project-setup` (closed pull
request #2, rejected three times); you may read it as evidence of what is hard, not as the design.

Report, in this order:

1. **Ready or not ready**, in one line, with the single most important reason.
2. **Size**, one of 1, 2, 3, 5, 8 (story points on this team's scale: 1 is under an hour, 3 is about half
   a day, 8 is too big and must be split), with the evidence from the code that sets it.
3. **Each acceptance criterion**: is it testable as written, and is anything it needs missing? Quote the
   criterion's label (A1, B3, ...). Say "fine" where it is fine.
4. **Missing criteria or cases** the story should have, each with the file and line that shows why.
5. **Scope**: the files the work must touch, counted, and anything in the story's scope that is not needed
   or outside it that is.
6. **Risks**, ranked, each with what would catch it.
7. **Questions only the owner can answer**, if any.

Be specific and checkable. Do not propose an implementation beyond what a criterion needs to be testable.
