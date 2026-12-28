"""Train a small, local GPT-2 style byte-level tokenizer for offline comparisons."""
import argparse
import os
from pathlib import Path

from scratch import local_output, workspace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
    with workspace() as tmp:
        os.environ["HF_HOME"] = tmp
        from tokenizers import Tokenizer, decoders, models, pre_tokenizers, processors, trainers
        from transformers import PreTrainedTokenizerFast
        words = [
            "Short sentences. Hello world, hello there! It isn't true. I've told you. They'd say it.",
            "Cat sat on the mat. A blank line follows.  \n\n\t  Heading. \n\n Next line... \r\n",
            "à á u ü μ 한국어 中國 猫犬 猫文 𝕒 Café héllo. 123 456 7890 12.34\t42",
            "àéïǹĒÊøñáßỆėĐΣΩσАБВÃñ سلامٌ한글사람中國府連仮名漢字",
            "[CLS] [MASK] <|endoftext|> --- \n| - | - |\n| Table | row |\n",
            "aaaaaaaaaaaaaaaaaaaaaaaaaa\n\n\n\n\n aaaaaaaaaaa\t\t     🍜 😃 🙂",
            "Across the river, a fisherman casts a long line. Ducks drift past the floating reeds.",
        ]
        model = Tokenizer(models.BPE())
        model.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
        model.decoder = decoders.ByteLevel()
        model.post_processor = processors.ByteLevel(trim_offsets=False)
        model.train_from_iterator(
            words * 4, trainers.BpeTrainer(vocab_size=650, show_progress=False,
                                           initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
                                           special_tokens=["<|endoftext|>"]))
        wrapper = PreTrainedTokenizerFast(tokenizer_object=model, model_max_length=512,
                                         eos_token="<|endoftext|>", bos_token="<|endoftext|>")
        wrapper.save_pretrained(local_output(args.folder))


if __name__ == "__main__":
    main()
