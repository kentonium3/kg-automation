---
title: CLI diagnostic output contract
doc_type: contract
status: approved
---
# CLI diagnostic contract
Inference failure retains exit1, status failed, error_class InferenceError and existing usage/cost fields. Adds error_code and error_stage, optional http_status. Codes and stages are fixed trusted strings. Unknown/mutated fields yield generic inference_failed/inference with no status. HTTP status must be exact integer100..599 and valid for the chosen HTTP category. No provider/issue/credential content or exception strings are output. Success behavior is unchanged.
