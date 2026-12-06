# payments-api (demo project for Because)

A tiny, dependency-free payments service used to demo Because. The code is
deliberately small; the interesting part is `.because/`, the decision vault:
every note is a decision, rejected alternative, code path or topic, and the
whole folder is a Relate graph that agents query.

Try (from this folder):

    because check
    because why src/payments/retry.py
    because intent "call the gateway directly from the HTTP handler" src/api/handlers.py
    because ask "why redis and not kafka"
