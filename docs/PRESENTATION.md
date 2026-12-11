# PresyoWatch presentation outline (10–15 minutes, then Q&A)

Group members and speaker assignments: pending. Use this as a rehearsal guide and explain the code in your own words.

1. **Problem and intended users (1 minute).** Explain basic commodity price monitoring and trend report and the three roles. State that records and fee/ceiling values are fictional.
2. **Scope and UI (1 minute).** Show desktop and phone. Explain navigation, labels and role-specific actions.
3. **Architecture (2 minutes).** Open /architecture. Trace browser → route → validated domain → SQLite and the external service boundary. Identify what is local and what is pending.
4. **Run the workflow (4 minutes).** Follow LOCAL-TESTING.md; show both a successful path and a rejected action. Explain the database constraints behind each.
5. **Code and course concepts (2 minutes).** Use README's course map and open the actual functions. Show prepared SQL, exceptions and tests. Explain Stage inheritance, overridden execute methods, private execution counter, recursive hierarchy total and pipeline logs.
6. **Before/after and verification (2 minutes).** Open /compare. Disclose when the baseline was created. Run the comparison and native suite; explain a failure the tests prevent.
7. **Limitations and next steps (1 minute).** Deployment, actual contributor evidence and group details are pending. Study ceilings are not legal controls; an alert is a signal to review.

Prepare answers: Why SQLite? How are unauthorized changes rejected? What if the external API is down? How do duplicate submissions behave? Why compare only matched markets? What happens when a late CSV row conflicts? Why are published records immutable until retracted?
