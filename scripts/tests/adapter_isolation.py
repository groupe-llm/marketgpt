"""CPU verification using a tiny randomly initialized Qwen3 and real PEFT switching."""

from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import torch
from marketgpt_eval.training import runtime
from marketgpt_eval.training.data import digest, save
from peft import LoraConfig, get_peft_model
from transformers import Qwen3Config, Qwen3ForCausalLM


def main():
    torch.set_num_threads(1)
    torch.manual_seed(17)
    base = Qwen3ForCausalLM(
        Qwen3Config(
            vocab_size=48,
            hidden_size=32,
            intermediate_size=64,
            head_dim=8,
            num_hidden_layers=1,
            num_attention_heads=4,
            num_key_value_heads=2,
            bos_token_id=1,
            eos_token_id=2,
            pad_token_id=0,
        )
    ).eval()
    tokens = torch.tensor([[1, 7, 9, 10]])
    with torch.inference_mode():
        baseline = base(tokens).logits.clone()
    shared = get_peft_model(
        base, LoraConfig(r=2, lora_alpha=8, target_modules=["v_proj"], task_type="CAUSAL_LM")
    ).eval()
    with torch.no_grad():
        for name, param in shared.named_parameters():
            if "lora_B" in name:
                param.normal_(std=2)

    class Tokenizer:
        chat_template = "tiny fixture"
        eos_token_id = 2

        def decode(self, ids, **_):
            return str(ids.tolist())

    with TemporaryDirectory() as folder, ExitStack() as stack:
        cfg = runtime.configuration().model_copy(update={"output": Path(folder)})
        save(Path(folder) / "summary.json", dict(template_sha256=digest(Tokenizer.chat_template)))
        stack.enter_context(patch.object(runtime, "configuration", return_value=cfg))
        stack.enter_context(
            patch.object(
                runtime,
                "identity",
                return_value=dict(adapter="fixture", max_new_tokens=3, max_seconds=60),
            )
        )
        stack.enter_context(patch.object(runtime, "runtime", return_value=(Tokenizer(), shared)))
        stack.enter_context(patch.object(runtime, "prefix", return_value=tokens[0].tolist()))
        # Inspect actual generation's first forward pass through the resident model.
        logits = []

        def record(_, args, output):
            logits.append(output.logits[0, -1].detach().clone())

        hook = base.register_forward_hook(record)
        first = []
        for variant in ["original", "specialized", "original"]:
            logits.clear()
            result = runtime.infer_measured({}, variant)
            assert result["tokens_in"] == 4 and result["tokens_out"] > 0
            first.append(logits[0])
        hook.remove()
        torch.testing.assert_close(first[0], baseline[0, -1], atol=1e-6, rtol=1e-5)
        torch.testing.assert_close(first[2], first[0], atol=0, rtol=0)
        assert not torch.allclose(first[0], first[1])
    print("PASS · tiny CPU Qwen3 / PEFT: original → adapter → original logits isolated")


if __name__ == "__main__":
    main()
