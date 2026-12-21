import { Accueil } from "./Accueil";
import { AmendementPage } from "./AmendementPage";
import { DossierPage } from "./DossierPage";
import { href, useRoute } from "./route";
import { ScrutinPage } from "./ScrutinPage";

export function App() {
  const route = useRoute();
  return (
    <>
      <header class="site">
        <a class="brand" href={href({ page: "accueil", q: "", statut: "", nature: "", num: 1 })}>
          Legidata
        </a>
        <span class="muted small">Parcours parlementaire et lois, depuis les sources officielles</span>
      </header>
      <main>
        {route.page === "dossier" ? (
          <DossierPage id={route.id} f={route.f} />
        ) : route.page === "amendement" ? (
          <AmendementPage id={route.id} />
        ) : route.page === "scrutin" ? (
          <ScrutinPage id={route.id} />
        ) : (
          <Accueil route={route} />
        )}
      </main>
      <footer class="site muted small">
        Sources : Assemblée nationale, Sénat (Dosleg, Ameli), DILA (JORF, LEGI, DOLE).{" "}
        <a href="/api/docs">API</a>
      </footer>
    </>
  );
}
