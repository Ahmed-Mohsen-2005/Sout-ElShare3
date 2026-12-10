"""Modelled social graph (task M3-05; blueprint 7.5). Not a measured Egyptian social network: every rule
and weight below is an assumption, labelled as such in the stored edges (SocialEdge.status = "assumption").

Ties come from the population's `friends` lists (built by the population engine with homophily) or, if a
population has none, are generated here with the same homophily idea. Each tie is typed by explicit rules:

  community     same governorate and area, but a different age group or spending level (neighbours)
  friend        same area type and age within 10 years
  interest      both online daily and both get news from social media (online interest-based tie)
  acquaintance  any other tie (stored as relationship_type "friend" with a lower weight)
  influence     direction from an opinion leader to a contact (replaces the base type for that direction)

Directed weight: w(j -> i) = TYPE_WEIGHT[type] x (0.5 + 0.5 x similarity(i, j)) x (1 + LEADER_BONUS if j leads).
Opinion leaders: the top LEADER_SHARE of agents by number of ties, then daily internet use, then id.
"""
from services.simulation.rng import stream

TYPE_WEIGHT = {"friend": 0.8, "community": 0.6, "interest": 0.5, "acquaintance": 0.4}
LEADER_SHARE = 0.10
LEADER_BONUS = 0.5
DEFAULT_DEGREE = 6
GRAPH_VERSION = "graph-2.0"


def similarity(a, b):
    """Homophily in [0, 1]: share of five attributes two agents have in common."""
    return (int(a["gov"] == b["gov"]) + int(a["urban"] == b["urban"]) + int(abs(a["age"] - b["age"]) < 10)
            + int(abs(a["quintile"] - b["quintile"]) <= 1) + int(a["internet"] == b["internet"])) / 5


def tie_type(a, b):
    close_age = abs(a["age"] - b["age"]) < 10
    if a["gov"] == b["gov"] and a["urban"] == b["urban"] and (not close_age or abs(a["quintile"] - b["quintile"]) > 1):
        return "community"
    if a["urban"] == b["urban"] and close_age:
        return "friend"
    if a["online_daily"] and b["online_daily"] and a.get("news") == b.get("news") == "سوشيال ميديا":
        return "interest"
    return "acquaintance"


def _generated_pairs(people, seed, k):
    """Homophily-weighted random ties for a population without `friends` (seeded)."""
    rng = stream(seed, "graph")
    pairs = set()
    nb = {p["id"]: set() for p in people}
    for p in people:
        others = [o for o in people if o is not p]
        target = min(k // 2, len(others))
        w = [1 + 4 * similarity(p, o) for o in others]
        while len(nb[p["id"]]) < target:
            o = rng.choices(others, weights=w)[0]
            pairs.add(tuple(sorted((p["id"], o["id"]))))
            nb[p["id"]].add(o["id"])
            nb[o["id"]].add(p["id"])
    return pairs


class Graph:
    def __init__(self, people, seed=0, k=DEFAULT_DEGREE):
        self.by_id = {p["id"]: p for p in people}
        if any("friends" in p for p in people):
            pairs = {tuple(sorted((p["id"], f))) for p in people for f in p.get("friends", []) if f in self.by_id and f != p["id"]}
            self.source = "population friends lists (homophily-weighted, population engine)"
        else:
            pairs = _generated_pairs(people, seed, k)
            self.source = f"generated here: homophily-weighted random ties, mean degree about {k}"
        self.pairs = sorted(pairs)
        self.neighbours = {pid: [] for pid in self.by_id}
        for a, b in self.pairs:
            self.neighbours[a].append(b)
            self.neighbours[b].append(a)
        rank = sorted(self.by_id, key=lambda i: (-len(self.neighbours[i]), -int(self.by_id[i]["online_daily"]), i))
        self.leaders = set(rank[:max(1, round(LEADER_SHARE * len(rank)))]) if self.pairs else set()
        self.edges = []          # directed: source speaks, target hears
        self.in_edges = {pid: [] for pid in self.by_id}
        for a, b in self.pairs:
            pa, pb = self.by_id[a], self.by_id[b]
            base, sim = tie_type(pa, pb), similarity(pa, pb)
            for s, t in ((a, b), (b, a)):
                lead = s in self.leaders
                e = {"source": s, "target": t, "type": "influence" if lead else base, "base_type": base,
                     "similarity": round(sim, 2),
                     "weight": round(TYPE_WEIGHT[base] * (0.5 + 0.5 * sim) * (1 + LEADER_BONUS * lead), 3)}
                self.edges.append(e)
                self.in_edges[t].append(e)
        for t in self.in_edges:
            self.in_edges[t].sort(key=lambda e: e["source"])

    def summary(self):
        n = len(self.by_id)
        types = {}
        for e in self.edges:
            types[e["type"]] = types.get(e["type"], 0) + 1
        return {"version": GRAPH_VERSION, "status": "assumption", "source": self.source, "nodes": n,
                "ties": len(self.pairs), "directed_edges": len(self.edges),
                "mean_degree": round(2 * len(self.pairs) / n, 2) if n else 0, "edge_types": types,
                "opinion_leaders": sorted(self.leaders),
                "rules": "type by explicit rules; weight = type weight x (0.5 + 0.5 x homophily) x 1.5 for opinion leaders",
                "type_weights": TYPE_WEIGHT}


def edge_records(run_id, graph):
    """Directed edges in the SocialEdge shape (relationship_type limited to the schema's values)."""
    return [{"id": f"{run_id}:{e['source']}>{e['target']}", "run_id": run_id, "source_persona_id": e["source"],
             "target_persona_id": e["target"], "relationship_type": "friend" if e["type"] == "acquaintance" else e["type"],
             "influence_weight": e["weight"], "status": "assumption"} for e in graph.edges]
