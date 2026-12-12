/**
 * Sidebar structure. In M2 this list is filtered by the user's role permissions from
 * GET /api/v1/me/menu; the server remains the only authority on what a user may do.
 */

export interface MenuItem {
  id: string;
  labelKey: string;
  path?: string;
  /** Module that delivers the page; shown as "coming soon" until built. */
  module?: string;
  children?: MenuItem[];
}

export const MENU: MenuItem[] = [
  { id: 'dashboard', labelKey: 'nav.dashboard', path: '/' },
  {
    id: 'masters',
    labelKey: 'nav.masters',
    children: [
      {
        id: 'designations',
        labelKey: 'nav.designations',
        path: '/masters/designations',
        module: 'M3',
      },
      { id: 'areas', labelKey: 'nav.areas', path: '/masters/areas', module: 'M3' },
      {
        id: 'member-search',
        labelKey: 'nav.memberSearch',
        path: '/masters/member-search',
        module: 'M4',
      },
      { id: 'banks', labelKey: 'nav.banks', path: '/masters/banks', module: 'M3' },
      { id: 'education', labelKey: 'nav.education', path: '/masters/education', module: 'M3' },
    ],
  },
  {
    id: 'mahal',
    labelKey: 'nav.mahal',
    children: [
      { id: 'add-family', labelKey: 'nav.addFamily', path: '/families/new', module: 'M4' },
      { id: 'view-family', labelKey: 'nav.viewFamily', path: '/families', module: 'M4' },
      {
        id: 'sub-committees',
        labelKey: 'nav.subCommittees',
        path: '/sub-committees',
        module: 'M1',
      },
    ],
  },
  {
    id: 'accounts',
    labelKey: 'nav.accounts',
    children: [
      { id: 'account-heads', labelKey: 'nav.accountHeads', path: '/accounts/heads', module: 'M7' },
      { id: 'income', labelKey: 'nav.income', path: '/accounts/income', module: 'M7' },
      { id: 'expense', labelKey: 'nav.expense', path: '/accounts/expense', module: 'M7' },
    ],
  },
  { id: 'reports', labelKey: 'nav.reports', path: '/reports', module: 'M10' },
  { id: 'profile', labelKey: 'nav.profile', path: '/profile', module: 'M2' },
  { id: 'settings', labelKey: 'nav.settings', path: '/settings', module: 'M1' },
  {
    id: 'user-management',
    labelKey: 'nav.userManagement',
    children: [
      { id: 'menus', labelKey: 'nav.menus', path: '/admin/menus', module: 'M2' },
      { id: 'roles', labelKey: 'nav.roles', path: '/admin/roles', module: 'M2' },
      { id: 'users', labelKey: 'nav.users', path: '/admin/users', module: 'M2' },
    ],
  },
];

export function flattenMenu(items: MenuItem[] = MENU, parents: MenuItem[] = []) {
  const out: { item: MenuItem; trail: MenuItem[] }[] = [];
  for (const item of items) {
    if (item.path) out.push({ item, trail: [...parents, item] });
    if (item.children) out.push(...flattenMenu(item.children, [...parents, item]));
  }
  return out;
}

/** Breadcrumb trail for a path: exact match first, then the longest matching prefix. */
export function trailFor(pathname: string): MenuItem[] {
  const entries = flattenMenu();
  const exact = entries.find((e) => e.item.path === pathname);
  if (exact) return exact.trail;
  const prefix = entries
    .filter((e) => e.item.path && e.item.path !== '/' && pathname.startsWith(`${e.item.path}/`))
    .sort((a, b) => (b.item.path?.length ?? 0) - (a.item.path?.length ?? 0))[0];
  return prefix ? prefix.trail : [];
}
