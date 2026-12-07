from app.services.assistant_commands import command_intent

def test_read_only_questions():
    assert command_intent("Show me remote jobs")== "remote_matches"
    assert command_intent("Which jobs have I applied to?")== "applications"
    assert command_intent("What interviews are coming up?")== "interviews"
    assert command_intent("How are my daily searches doing?")== "searches"
    assert command_intent("What should I do next?")== "briefing"

def test_actions_are_not_dispatched():
    for text in ["Apply to all jobs","Submit an application","Send email","Run daily search","Tailor my resume"]:
        assert command_intent(text)=="help"
