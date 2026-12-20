import type { MenuNode } from '../lib/menu';
import type { Me } from '../lib/types';

const leaf = (code: string, label_en: string, route: string, label_ml = ''): MenuNode => ({
  code,
  label_en,
  label_ml,
  route,
  icon: '',
  children: [],
});
const group = (code: string, label_en: string, children: MenuNode[], label_ml = ''): MenuNode => ({
  code,
  label_en,
  label_ml,
  route: '',
  icon: '',
  children,
});

/** Same shape as the seeded menus (backend modules/identity/seed.py). */
export const FULL_MENU: MenuNode[] = [
  leaf('dashboard', 'Dashboard', '/', 'ഡാഷ്ബോർഡ്'),
  group('masters', 'Masters', [
    leaf('designations', 'Designations', '/masters/designations'),
    leaf('areas', 'Area', '/masters/areas'),
    leaf('member_search', 'Member Search', '/masters/member-search'),
    leaf('banks', 'Bank', '/masters/banks'),
    leaf('education', 'Education', '/masters/education'),
  ]),
  group('mahal', 'Mahal', [
    leaf('families', 'Families', '/families'),
    leaf('sub_committees', 'Sub Committee', '/sub-committees'),
  ]),
  group('accounts', 'Accounts', [
    leaf('account_heads', 'Account Head', '/accounts/heads'),
    leaf('income', 'Income', '/accounts/income'),
    leaf('expense', 'Expense', '/accounts/expense'),
  ]),
  leaf('reports', 'Reports', '/reports'),
  leaf('profile', 'Profile', '/profile'),
  group('setup', 'Setting', [
    leaf('settings', 'Mahal Profile', '/settings'),
    leaf('financial_years', 'Financial Years', '/settings/years'),
  ]),
  group('user_management', 'User Management', [
    leaf('menus', 'Main Menu and Sub Menu', '/admin/menus'),
    leaf('roles', 'User Role', '/admin/roles'),
    leaf('users', 'Users', '/admin/users'),
  ]),
];

export const SUPER_ME: Me = {
  id: '99999999-9999-9999-9999-999999999999',
  username: 'root',
  full_name: 'Root Admin',
  email: 'root@example.org',
  phone: '',
  language: 'en',
  is_superuser: true,
  role: { id: 'r-super', name: 'Super Admin', code: 'super_admin' },
  must_reset_password: false,
  mfa_enabled: true,
  mfa_required: true,
  mfa_setup_pending: false,
  permissions: {},
  field_groups: ['member_contact', 'aid_data'],
  version: 1,
};

export const VIEWER_ME: Me = {
  ...SUPER_ME,
  id: '88888888-8888-8888-8888-888888888888',
  username: 'viewer1',
  full_name: 'Viewer One',
  is_superuser: false,
  role: { id: 'r-viewer', name: 'Viewer', code: 'viewer' },
  mfa_enabled: false,
  mfa_required: false,
  permissions: { dashboard: ['view'], sub_committees: ['view'], reports: ['view'] },
  field_groups: [],
};
