import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { NamedMaster } from '../../lib/types';
import { MasterList } from './MasterList';

export function DesignationsPage() {
  const { t } = useTranslation();
  return (
    <MasterList
      title={t('masters.designations.title')}
      menu="designations"
      listPath="/masters/designations"
      itemBase="/masters/designations"
      queryKey={['masters', 'designations']}
      paginated
      emptyText={t('masters.designations.empty')}
      addLabel={t('masters.designations.add')}
    />
  );
}

export function AreasPage() {
  const { t } = useTranslation();
  return (
    <MasterList
      title={t('masters.areas.title')}
      menu="areas"
      listPath="/masters/areas"
      itemBase="/masters/areas"
      queryKey={['masters', 'areas']}
      extra="ward_no"
      paginated
      emptyText={t('masters.areas.empty')}
      addLabel={t('masters.areas.add')}
    />
  );
}

/** Three linked lists: pick a level to see its categories, pick a category to see its specs. */
export function EducationPage() {
  const { t } = useTranslation();
  const [level, setLevel] = useState<NamedMaster | null>(null);
  const [category, setCategory] = useState<NamedMaster | null>(null);
  return (
    <div>
      <h1 className="mb-1 text-2xl font-semibold">{t('masters.education.title')}</h1>
      <p className="mb-4 max-w-prose text-sm text-slate-600">{t('masters.education.intro')}</p>
      <div className="grid gap-6 lg:grid-cols-3">
        <MasterList
          headingLevel={2}
          title={t('masters.education.levels')}
          menu="education"
          listPath="/masters/education/levels"
          itemBase="/masters/education/levels"
          queryKey={['masters', 'education', 'levels']}
          extra="order"
          emptyText={t('masters.education.levelsEmpty')}
          addLabel={t('masters.education.addLevel')}
          selectedId={level?.id}
          onSelect={(item) => {
            setLevel(item);
            setCategory(null);
          }}
        />
        {level ? (
          <MasterList
            key={level.id}
            headingLevel={2}
            title={t('masters.education.categoriesOf', { name: level.name })}
            menu="education"
            listPath={`/masters/education/levels/${level.id}/categories`}
            itemBase="/masters/education/categories"
            queryKey={['masters', 'education', 'categories', level.id]}
            extra="order"
            emptyText={t('masters.education.categoriesEmpty')}
            addLabel={t('masters.education.addCategory')}
            selectedId={category?.id}
            onSelect={setCategory}
          />
        ) : (
          <Hint text={t('masters.education.pickLevel')} />
        )}
        {category ? (
          <MasterList
            key={category.id}
            headingLevel={2}
            title={t('masters.education.specsOf', { name: category.name })}
            menu="education"
            listPath={`/masters/education/categories/${category.id}/specs`}
            itemBase="/masters/education/specs"
            queryKey={['masters', 'education', 'specs', category.id]}
            extra="order"
            emptyText={t('masters.education.specsEmpty')}
            addLabel={t('masters.education.addSpec')}
          />
        ) : (
          <Hint text={t('masters.education.pickCategory')} />
        )}
      </div>
    </div>
  );
}

function Hint({ text }: { text: string }) {
  return (
    <p className="self-start rounded-lg border border-dashed border-slate-300 bg-white p-6 text-sm text-slate-600">
      {text}
    </p>
  );
}
