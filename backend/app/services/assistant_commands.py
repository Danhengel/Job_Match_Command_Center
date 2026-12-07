"""Read-only conversational intent routing. No model output can execute actions."""
import re

INTENTS=("briefing","matches","remote_matches","local_matches","applications","interviews","searches","followups","help")

def command_intent(message):
    q=" ".join(re.findall(r"[a-z0-9]+",message.lower()))
    if not q: return "help"
    # Explicit action requests are directed to controls, not executed by chat.
    if re.search(r"\b(apply|submit|send|delete|cancel|enable|disable|schedule|tailor|upload|run|start|change)\b",q):
        # Questions about past applications are read-only.
        if not re.search(r"\b(have i|did i|already|how many|which jobs|where have)\b",q):
            return "help"
    if re.search(r"\b(interviews?|interviewing)\b",q): return "interviews"
    if re.search(r"\b(follow ups?|followups?|follow up|recruiters?|responses?|replies)\b",q): return "followups"
    if re.search(r"\b(applications?|applied|apply|submitted|submissions?)\b",q): return "applications"
    if re.search(r"\b(saved searches|daily searches|daily search|search status|automation|scheduled searches)\b",q): return "searches"
    if re.search(r"\b(remote|work from home)\b",q): return "remote_matches"
    if re.search(r"\b(local|tampa|hybrid|nearby)\b",q): return "local_matches"
    if re.search(r"\b(jobs?|matches|positions?|opportunities|roles?)\b",q): return "matches"
    if re.search(r"\b(briefing|summary|progress|status|today|next|overview)\b",q): return "briefing"
    return "help"

def approved_action_links():
    return [
        {"label":"Find jobs or refresh search","href":"/jobs"},
        {"label":"Prepare resumes and enable daily searches","href":"/career-assistant"},
        {"label":"Review tracked applications","href":"/applications"},
        {"label":"Prepare for interviews","href":"/interviews"},
    ]
