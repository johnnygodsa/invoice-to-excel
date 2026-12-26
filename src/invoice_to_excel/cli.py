import argparse
import asyncio
import sys
from pathlib import Path

from .export import write_csv, write_xlsx
from .layouts import BUILTIN_DIR, ConfigError, load_layouts
from .llm import AnthropicProvider, LLMError, OpenAIProvider, Provider
from .pipeline import process_folder


def build_provider(args: argparse.Namespace) -> Provider | None:
    if args.llm == "anthropic":
        return AnthropicProvider(args.model)
    if args.llm == "openai":
        if not args.model:
            raise LLMError("--llm openai needs --model")
        return OpenAIProvider(args.model, args.base_url)
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="invoice-to-excel",
        description="Turn a folder of invoice PDFs into a checked Excel workbook.",
    )
    parser.add_argument("folder", type=Path, help="folder with the PDF invoices")
    parser.add_argument("-o", "--output", type=Path, default=Path("invoices.xlsx"))
    parser.add_argument("--csv", type=Path, metavar="DIR", help="also write CSV files here")
    parser.add_argument("--vendors", type=Path, default=BUILTIN_DIR, metavar="DIR",
                        help="vendor layouts (default: the three sample ones)")  # fmt: skip
    parser.add_argument("--llm", choices=["off", "anthropic", "openai"], default="off",
                        help="for unknown layouts; sends their text out")  # fmt: skip
    parser.add_argument("--model", help="LLM model name")
    parser.add_argument("--base-url", help="OpenAI-compatible server URL")
    args = parser.parse_args(argv)

    try:
        if not args.folder.is_dir():
            raise ConfigError(f"not a folder: {args.folder}")
        if args.output.suffix.lower() != ".xlsx":
            raise ConfigError("the output file must end in .xlsx")
        layouts = load_layouts(args.vendors)
        invoices = asyncio.run(process_folder(args.folder, layouts, build_provider(args)))
        if not invoices:
            raise ConfigError(f"no PDF files in {args.folder}")
        write_xlsx(invoices, args.output)
        if args.csv:
            write_csv(invoices, args.csv)
    except (ConfigError, LLMError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    flagged = [i for i in invoices if i.issues]
    print(f"{len(invoices)} files: {len(invoices) - len(flagged)} OK, {len(flagged)} need review")
    for invoice in flagged:
        for issue in invoice.issues:
            print(f"  {invoice.file}: {issue.field}: {issue.reason}")
    print(f"Wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
