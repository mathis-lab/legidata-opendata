import { useState } from "preact/hooks";
import { diffMots } from "./diff";
import type { LigneArticle, Operation } from "./types";

// Vue « git diff » des opérations lues dans le dispositif : un bloc par opération, avec la
// partie visée en en-tête, le texte retiré en rouge (-) et le texte ajouté en vert (+).

const majuscule = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function Ligne({ signe, children, classe }: { signe: string; children: preact.ComponentChildren; classe: string }) {
  return (
    <div class={`ligne ${classe}`}>
      <span class="signe" aria-hidden="true">
        {signe}
      </span>
      <span class="corps">{children}</span>
    </div>
  );
}

function Remplacement({ avant, apres }: { avant: string; apres: string }) {
  const morceaux = diffMots(avant, apres);
  return (
    <>
      <Ligne signe="-" classe="moins">
        {morceaux.filter((m) => m.type !== "+").map((m, i) => (m.type === "-" ? <del key={i}>{m.texte}</del> : m.texte))}
      </Ligne>
      <Ligne signe="+" classe="plus">
        {morceaux.filter((m) => m.type !== "-").map((m, i) => (m.type === "+" ? <ins key={i}>{m.texte}</ins> : m.texte))}
      </Ligne>
    </>
  );
}

function Bloc({ op, division }: { op: Operation; division: string | null }) {
  const ou = op.cible ?? division ?? "texte";
  let corps: preact.ComponentChildren;
  switch (op.type) {
    case "remplace":
      corps = <Remplacement avant={op.avant ?? ""} apres={op.apres ?? ""} />;
      break;
    case "insere":
      corps = (
        <>
          {op.ancre ? (
            <Ligne signe=" " classe="contexte">
              … {op.ancre} … <span class="muted">(insertion {op.position === "avant" ? "avant" : "après"} ces mots)</span>
            </Ligne>
          ) : op.position === "fin" ? (
            <Ligne signe=" " classe="contexte">
              <span class="muted">(ajout à la fin de {ou})</span>
            </Ligne>
          ) : null}
          <Ligne signe="+" classe="plus">
            {op.apres}
          </Ligne>
        </>
      );
      break;
    case "supprime":
      corps = (
        <Ligne signe="-" classe="moins">
          {op.avant ?? <span class="entier">{majuscule(ou)} : supprimé en entier</span>}
        </Ligne>
      );
      break;
    case "redige":
      corps = (
        <>
          <Ligne signe="-" classe="moins">
            <span class="entier">Rédaction en vigueur de {ou}</span>
          </Ligne>
          <Ligne signe="+" classe="plus">
            {op.apres}
          </Ligne>
        </>
      );
      break;
    case "credits":
      corps = (
        <Ligne signe="±" classe="contexte">
          Mouvement de crédits entre programmes : voir le tableau du dispositif.
        </Ligne>
      );
      break;
    default:
      corps = (
        <Ligne signe="+" classe="plus">
          {op.apres}
        </Ligne>
      );
  }
  return (
    <div class="bloc">
      <div class="entete mono">@@ {majuscule(ou)} @@</div>
      {corps}
    </div>
  );
}

export function Diff({ operations, division }: { operations: Operation[]; division: string | null }) {
  if (operations.length === 0) return <p class="empty">Aucune modification reconnue dans le dispositif : voir le texte ci-dessous.</p>;
  return (
    <div class="diff">
      {operations.map((op, i) => (
        <Bloc key={i} op={op} division={division} />
      ))}
    </div>
  );
}

// Article entier, alinéa par alinéa, avec les modifications appliquées : contexte en gris,
// alinéa modifié en -/+ mot à mot, supprimé en rouge, ajouté en vert. Loin d'une
// modification (plus de CONTEXTE alinéas), les alinéas inchangés sont repliés.
const CONTEXTE = 2;

const change = (l: LigneArticle) => l.avant !== l.apres;

function Num({ n }: { n: number | null }) {
  return <span class="num">{n ?? "+"}</span>;
}

export function ArticleDiff({ lignes }: { lignes: LigneArticle[] }) {
  const [tout, setTout] = useState(false);
  const proches = lignes.map((_, i) =>
    lignes.slice(Math.max(0, i - CONTEXTE), i + CONTEXTE + 1).some(change),
  );
  const rendu: preact.ComponentChildren[] = [];
  let replies = 0;
  const replier = (cle: number) => {
    if (replies === 0) return;
    rendu.push(
      <button key={`r${cle}`} type="button" class="replie" onClick={() => setTout(true)}>
        … {replies} alinéa{replies > 1 ? "s" : ""} inchangé{replies > 1 ? "s" : ""}
      </button>,
    );
    replies = 0;
  };
  lignes.forEach((l, i) => {
    if (!tout && !change(l) && !proches[i]) {
      replies++;
      return;
    }
    replier(i);
    if (!change(l))
      rendu.push(
        <Ligne key={i} signe=" " classe="contexte">
          <Num n={l.numero} />
          {l.apres}
        </Ligne>,
      );
    else if (l.avant === null)
      rendu.push(
        <Ligne key={i} signe="+" classe="plus">
          <Num n={null} />
          {l.apres}
        </Ligne>,
      );
    else if (l.apres === null)
      rendu.push(
        <Ligne key={i} signe="-" classe="moins">
          <Num n={l.numero} />
          {l.avant}
        </Ligne>,
      );
    else {
      const morceaux = diffMots(l.avant, l.apres);
      rendu.push(
        <Ligne key={`${i}-`} signe="-" classe="moins">
          <Num n={l.numero} />
          {morceaux.filter((m) => m.type !== "+").map((m, k) => (m.type === "-" ? <del key={k}>{m.texte}</del> : m.texte))}
        </Ligne>,
        <Ligne key={`${i}+`} signe="+" classe="plus">
          <Num n={l.numero} />
          {morceaux.filter((m) => m.type !== "-").map((m, k) => (m.type === "+" ? <ins key={k}>{m.texte}</ins> : m.texte))}
        </Ligne>,
      );
    }
  });
  replier(lignes.length);
  return (
    <div class="diff">
      <div class="bloc article">{rendu}</div>
    </div>
  );
}
