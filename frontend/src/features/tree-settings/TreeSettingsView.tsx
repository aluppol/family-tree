import type { ReactElement } from 'react';
import { PageContainer, PageHeader } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { InvitationsSection, type TreeInvitations } from './InvitationsSection';
import { type LeavingChoices, LeavingSection } from './LeavingSection';
import { type MemberListing, MembersSection } from './MembersSection';
import { RenameFamilyTreeSection } from './RenameFamilyTreeSection';
import styles from './TreeSettings.module.scss';
import type { FamilyTreeRename } from './useFamilyTreeRename';

export interface TreeSettingsViewProps {
  name: FamilyTreeRename;
  members: MemberListing;
  invitations: TreeInvitations;
  actions: LeavingChoices | null;
}

export function TreeSettingsView({ name, members, invitations, actions }: TreeSettingsViewProps): ReactElement {
  const t = useT();
  return (
    <PageContainer>
      <PageHeader title={t('treeSettings.title')} />
      <div className={styles.sections}>
        <RenameFamilyTreeSection rename={name} />
        <MembersSection members={members} />
        <InvitationsSection invitations={invitations} />
        {actions !== null && <LeavingSection leaving={actions} />}
      </div>
    </PageContainer>
  );
}
