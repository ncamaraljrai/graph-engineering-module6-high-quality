# Security Rubric
- S1: untrusted input cannot alter queries or escape intended path boundaries.
- S2: authorization and tenant isolation are enforced before data disclosure.
- S3: secrets are not embedded or exposed.
- S4: remote fetch/deserialization operations do not grant attacker control.
- S5: transport verification is not disabled.
