/**
 * Sidebar and breadcrumbs. The menu tree comes from GET /api/v1/me/menu, already filtered by
 * the user's role; the server remains the only authority on what a user may do.
 */

export interface MenuNode {
  code: string;
  label_en: string;
  label_ml: string;
  route: string;
  icon: string;
  children: MenuNode[];
}

/** Every page path the app knows, with the module that delivers it (for "coming soon"). */
export const PAGE_MODULES: Record<string, string> = {
  '/masters/designations': 'M3',
  '/masters/areas': 'M3',
  '/masters/member-search': 'M4',
  '/masters/banks': 'M3',
  '/masters/education': 'M3',
  '/families': 'M4',
  '/sub-committees': 'M1',
  '/accounts/heads': 'M7',
  '/accounts/income': 'M7',
  '/accounts/expense': 'M7',
  '/reports': 'M10',
  '/audit-log': 'M14',
  '/profile': 'M2',
  '/settings': 'M1',
  '/settings/years': 'M1',
  '/settings/backup': 'M14',
  '/settings/data-requests': 'M14',
  '/admin/menus': 'M2',
  '/admin/roles': 'M2',
  '/admin/users': 'M2',
};

export function labelOf(node: Pick<MenuNode, 'label_en' | 'label_ml'>, lang: string): string {
  return lang === 'ml' && node.label_ml ? node.label_ml : node.label_en;
}

export function flattenTree(tree: MenuNode[], parents: MenuNode[] = []) {
  const out: { node: MenuNode; trail: MenuNode[] }[] = [];
  for (const node of tree) {
    if (node.route) out.push({ node, trail: [...parents, node] });
    if (node.children.length) out.push(...flattenTree(node.children, [...parents, node]));
  }
  return out;
}

/** Breadcrumb trail for a path: exact match first, then the longest matching prefix. */
export function trailFor(pathname: string, tree: MenuNode[]): MenuNode[] {
  const entries = flattenTree(tree);
  const exact = entries.find((e) => e.node.route === pathname);
  if (exact) return exact.trail;
  const prefix = entries
    .filter((e) => e.node.route !== '/' && pathname.startsWith(`${e.node.route}/`))
    .sort((a, b) => b.node.route.length - a.node.route.length)[0];
  return prefix ? prefix.trail : [];
}

/** Only same-site paths are accepted as a post-login destination (no open redirect). */
export function safeNext(next: unknown): string {
  if (typeof next !== 'string' || !next.startsWith('/') || next.startsWith('//')) return '/';
  if (next.startsWith('/login')) return '/';
  return next;
}
