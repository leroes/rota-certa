from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def render_com_cairosvg(svg: Path, destino: Path, tamanho: int) -> bool:
    try:
        import cairosvg
    except (ImportError, OSError):
        return False

    cairosvg.svg2png(
        url=str(svg),
        write_to=str(destino),
        output_width=tamanho,
        output_height=tamanho,
    )
    return True


def render_com_cli(svg: Path, destino: Path, tamanho: int) -> str | None:
    rsvg = shutil.which("rsvg-convert")
    if rsvg:
        subprocess.run(
            [rsvg, "-w", str(tamanho), "-h", str(tamanho), "-o", str(destino), str(svg)],
            check=True,
        )
        return "rsvg-convert"

    inkscape = shutil.which("inkscape")
    if inkscape:
        subprocess.run(
            [
                inkscape,
                str(svg),
                "--export-type=png",
                f"--export-filename={destino}",
                "-w",
                str(tamanho),
                "-h",
                str(tamanho),
            ],
            check=True,
        )
        return "inkscape"

    magick = shutil.which("magick")
    if magick:
        subprocess.run(
            [
                magick,
                "-background",
                "none",
                "-density",
                "384",
                str(svg),
                "-resize",
                f"{tamanho}x{tamanho}",
                str(destino),
            ],
            check=True,
        )
        return "ImageMagick (magick)"

    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera ícones PNG (192x192 e 512x512) a partir de icon.svg.")
    parser.add_argument("--input", default="icon.svg", help="Arquivo SVG de origem (padrão: icon.svg).")
    parser.add_argument("--out-dir", default=".", help="Pasta de saída (padrão: pasta atual).")
    parser.add_argument(
        "--sizes",
        type=int,
        nargs="+",
        default=[192, 512],
        help="Tamanhos em pixels (padrão: 192 512).",
    )
    args = parser.parse_args()

    svg = Path(args.input).resolve()
    if not svg.is_file():
        print(f"ERRO: arquivo SVG não encontrado: {svg}", file=sys.stderr)
        sys.exit(1)

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    for tamanho in args.sizes:
        destino = out_dir / f"icon-{tamanho}.png"
        if render_com_cairosvg(svg, destino, tamanho):
            motor = "cairosvg"
        else:
            motor = render_com_cli(svg, destino, tamanho)

        if not motor:
            print(
                "ERRO: nenhum conversor SVG -> PNG disponível.\n"
                "Instale uma das opções abaixo e rode novamente:\n"
                "  • Python (Linux/macOS/cloud): pip install cairosvg\n"
                "  • CLI leve (Debian/Ubuntu):   sudo apt install librsvg2-bin\n"
                "  • Windows/macOS:              Inkscape ou ImageMagick (magick)",
                file=sys.stderr,
            )
            sys.exit(1)

        kb = destino.stat().st_size / 1024
        print(f"OK: {destino.name} ({tamanho}x{tamanho}, {kb:.1f} KB) via {motor}")


if __name__ == "__main__":
    main()