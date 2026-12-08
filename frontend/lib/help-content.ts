// The text of the help page (/help), for a musician who has never used the app. It comes from the
// novice review (docs/reviews/2026-12-08-novice-ux.md). Statements the review could not verify
// (what a check costs and who pays, how long it takes, how long traces are kept, where each
// platform wants the upload text) are left out until their wording is decided.

export const HELP_STEPS: { title: string; text: string }[] = [
  {
    title: "Describe your track",
    text:
      "Title, artist, which AI tool you used and on which plan, what was made with AI and what " +
      "by you, where you want to release it, and whether you want to earn money.",
  },
  {
    title: "We check it",
    text:
      "For the AI tool's license and for each platform you chose, the agent looks up the " +
      "official rules (saved copies, each with a date) and answers: may you release this, and may " +
      "you earn money with it? Every answer quotes the rule it is based on.",
  },
  {
    title: "You decide",
    text:
      "Read the result. You can accept each answer, change one (with a reason), or reject the " +
      "whole report. When you approve, the report is final.",
  },
  {
    title: "Use the upload pack",
    text:
      "After you approve, you can get a text and a to-do list for each platform to use when " +
      "you upload.",
  },
];

export const HELP_MORE =
  "Several tracks of one release: use Catalog (the album form). History lists earlier checks. " +
  "The Policy watcher tells you whether the saved rules are still the current ones.";

export const HELP_RESULTS: { term: string; meaning: string }[] = [
  { term: "Allowed", meaning: "The rules we found allow this." },
  {
    term: "Allowed with conditions",
    meaning: "Allowed, but you must do something, for example label the track as AI-made.",
  },
  { term: "Not allowed", meaning: "The rules we found do not allow it." },
  {
    term: "Unclear",
    meaning:
      "The rules do not say, or the check could not finish. Ask the platform or your distributor.",
  },
  {
    term: "Monetization (earning money)",
    meaning:
      "A second question next to the verdict. A track can be allowed on a platform and still " +
      "not allowed to earn money, for example because of the AI tool's plan.",
  },
  { term: "Required actions", meaning: "Things to do before or when you upload." },
  {
    term: "Conditions for earning money",
    meaning: "Things that must stay true while you earn money.",
  },
];

export const HELP_BLOCKED =
  "A red banner \"Monetization is blocked by the AI tool license\" means: the tool's own terms " +
  "do not let you earn money with this track on your plan. The platform results below do not " +
  "change that.";

export const HELP_FAQ: { question: string; answer: string }[] = [
  {
    question: "Is this legal advice?",
    answer:
      "No. It compares your description with published rules and quotes them. Rules can be read " +
      "in different ways and change over time; ask a lawyer if a lot depends on it.",
  },
  {
    question: "Do you check my audio?",
    answer:
      "No. The result is based on what you type. The optional audio upload only shows the " +
      "file's length, format and tags and plays it back; it does not change the result, and the " +
      "file is not saved.",
  },
  {
    question: "Why do I need an access code?",
    answer: "The code keeps the service to the people it is meant for.",
  },
  {
    question: "Who sees my checks?",
    answer:
      "Everyone who has the same access code can see all checks in History. Do not enter " +
      "anything you do not want them to see. The text you type is sent to an AI service to " +
      "produce the answers.",
  },
  {
    question: "What does \"Approve\" do?",
    answer:
      "It makes the report final and unlocks the upload pack. It means \"I have read this\", " +
      "not \"I am sure it is right\".",
  },
  {
    question: "What does \"Override\" do?",
    answer:
      "It changes one platform's answer to the one you choose, with your reason written next " +
      "to it. Use it only if you know something the rules do not say, for example your " +
      "distributor told you. The AI tool's license cannot be changed.",
  },
  {
    question: "What does \"Reject\" do?",
    answer:
      "It marks the report as rejected, with your reason. There is no upload pack for a " +
      "rejected report.",
  },
  {
    question: "What if the answer is \"Unclear\"?",
    answer:
      "It is a valid answer: the saved rules do not decide your case. Ask the platform or your " +
      "distributor, then keep their answer.",
  },
  {
    question: "Why does the license block earning money?",
    answer:
      "Many AI tools allow commercial use only on paid plans, or only if you downloaded the " +
      "file from the tool itself. Check the plan and the download field you entered.",
  },
  {
    question: "What is the upload pack?",
    answer:
      "For each platform you chose: a short text about the AI use that you can paste where the " +
      "platform asks, and a checklist of the actions from your report.",
  },
  {
    question: "Can I check a whole album?",
    answer:
      "Yes: Catalog, fill in the album once, add the tracks, tick what was made with AI, and " +
      "create the album. The checks start on the next screen; each track still needs its own " +
      "approval.",
  },
  {
    question: "Where do the rules come from?",
    answer:
      "From saved copies of the official pages of the platforms and tools, each with a date. " +
      "The Policy watcher compares them with the live pages and tells you when a change looks " +
      "important. It only reports; it does not change the saved rules.",
  },
];

export const HELP_GLOSSARY: { term: string; definition: string }[] = [
  { term: "AI persona", definition: "An artist that is a made-up character, not a real person." },
  { term: "Allowed with conditions", definition: "Allowed if you do what the report lists." },
  { term: "Approve", definition: "You accept the report; it becomes final." },
  { term: "Catalog", definition: "Several tracks checked together (an album or release)." },
  { term: "Composition", definition: "The musical idea: melody, harmony, structure." },
  {
    term: "Content ID",
    definition: "YouTube's system that finds uploaded music that matches a rights holder's music.",
  },
  {
    term: "Disclosure (AI label)",
    definition: "Telling the platform or listeners that AI was used.",
  },
  {
    term: "Distributor",
    definition: "The service that delivers your music to streaming platforms, for example Amuse.",
  },
  { term: "Draft report", definition: "The report before you decided." },
  { term: "Instrumental", definition: "The played or produced backing music without vocals." },
  {
    term: "Monetization",
    definition: "Earning money with the track (streams, ads, licensing).",
  },
  {
    term: "Official download",
    definition: "A file you got through the AI tool's own download, not a screen recording.",
  },
  { term: "Override", definition: "Change one answer of the report, with a reason." },
  {
    term: "Plan",
    definition: "Your subscription level at the AI tool when you made the track (Free, Pro, Premier).",
  },
  { term: "Policy snapshot", definition: "A dated saved copy of an official rules page." },
  {
    term: "Policy watcher",
    definition: "The page that checks whether the saved copies are still current.",
  },
  { term: "Remix", definition: "A track made from someone else's track." },
  {
    term: "Required action",
    definition: "Something you must do before or when you upload.",
  },
  { term: "Run", definition: "One check of one track." },
  { term: "Unclear", definition: "The rules do not decide the case." },
  {
    term: "Upload pack",
    definition: "Texts and a checklist for each platform, made from your approved report.",
  },
  { term: "Voice clone", definition: "An AI voice made to sound like a real person." },
  {
    term: "YPP (YouTube Partner Program)",
    definition: "The YouTube program that lets channels earn money.",
  },
];
