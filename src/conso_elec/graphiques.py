"""Style commun des graphiques du projet (mêmes règles que le notebook d'analyse)."""

import matplotlib

matplotlib.use("Agg")  # rendu sans écran (scripts, GitHub Actions)
import matplotlib.pyplot as plt  # noqa: E402

# 2 couleurs validées (lisibles par les daltoniens) + encres neutres.
BLEU, ORANGE = "#257de0", "#f47230"
ENCRE, ENCRE_2, GRILLE, AXE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"


def appliquer_style() -> None:
    plt.rcParams.update({
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
        "font.family": "sans-serif", "font.size": 11, "text.color": ENCRE,
        "axes.edgecolor": AXE, "axes.labelcolor": ENCRE_2, "axes.spines.top": False,
        "axes.spines.right": False, "axes.grid": True, "axes.grid.axis": "y",
        "grid.color": GRILLE, "grid.linewidth": 0.8, "xtick.color": ENCRE_2,
        "ytick.color": ENCRE_2, "lines.linewidth": 2, "figure.dpi": 110,
        "savefig.dpi": 160, "savefig.bbox": "tight",
    })


def fr(x: float, decimales: int = 1) -> str:
    """Nombre au format français : virgule décimale."""
    return f"{x:.{decimales}f}".replace(".", ",")


def titrer(ax, titre: str, sous_titre: str) -> None:
    """Titre = le message du graphique ; sous-titre = ce qui est mesuré."""
    ax.set_title(titre, loc="left", fontsize=14, fontweight="bold", pad=26)
    ax.text(0, 1.02, sous_titre, transform=ax.transAxes, color=ENCRE_2, fontsize=10.5)


def etiqueter_fins(ax, x, valeurs: dict[str, float], ecart_min: float) -> None:
    """Écrit le nom de chaque courbe à droite de sa dernière valeur, sans chevauchement.

    `valeurs` : {nom: dernière valeur}. Les étiquettes trop proches sont écartées
    d'au moins `ecart_min` (en unités de l'axe Y).
    """
    places = []
    for nom, y in sorted(valeurs.items(), key=lambda kv: kv[1]):
        if places and y - places[-1][1] < ecart_min:
            y = places[-1][1] + ecart_min
        places.append((nom, y))
    for nom, y in places:
        ax.text(x, y, nom, color=ENCRE, va="center", fontsize=10.5)
