import type { ReactElement, SubmitEvent } from 'react';
import type { FamilyTreeOverview, NewTreeInvitation } from '../../api/types';
import { Button, Dialog, DialogFormActions, InlineError, TextField } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import { invitationLinkOf } from '../../lib/invitationLinks';
import { formatTimestampDate } from '../dates/format';
import styles from './TreeSettings.module.scss';
import { useInviteRelative } from './treeInvitationQueries';
import { useInvitationLinkSharing } from './useInvitationLinkSharing';

export interface InviteRelativeDialogProps {
  familyTreeOverview: FamilyTreeOverview;
  onClose: () => void;
}

export function InviteRelativeDialog({ familyTreeOverview, onClose }: InviteRelativeDialogProps): ReactElement {
  const t = useT();
  const inviteRelative = useInviteRelative(familyTreeOverview.id);
  function handleSubmit(event: SubmitEvent<HTMLFormElement>): void {
    event.preventDefault();
    if (!inviteRelative.isPending) {
      inviteRelative.mutate();
    }
  }
  return (
    <Dialog isOpen title={t('treeSettings.invite')} onClose={onClose}>
      {inviteRelative.data === undefined ? (
        <form className={styles.dialogForm} noValidate onSubmit={handleSubmit}>
          <p>{t('treeSettings.inviteExplanation', { tree: familyTreeOverview.name })}</p>
          <InlineError error={inviteRelative.error} />
          <DialogFormActions submitLabel={t('treeSettings.makeLink')} pendingLabel={t('treeSettings.makingLink')} isPending={inviteRelative.isPending} onCancel={onClose} />
        </form>
      ) : (
        <InvitationLinkView newTreeInvitation={inviteRelative.data} treeName={familyTreeOverview.name} />
      )}
    </Dialog>
  );
}

function InvitationLinkView({ newTreeInvitation, treeName }: { newTreeInvitation: NewTreeInvitation; treeName: string }): ReactElement {
  const t = useT();
  const link = invitationLinkOf(newTreeInvitation);
  const invitationLinkSharing = useInvitationLinkSharing(link, treeName);
  return (
    <div className={styles.dialogForm}>
      <TextField label={t('treeSettings.linkLabel')} value={link} readOnly />
      <p>{t('treeSettings.linkExpiry', { date: formatTimestampDate(t, newTreeInvitation.expires_at) })}</p>
      <InlineError error={invitationLinkSharing.copyRefusal} />
      {invitationLinkSharing.isCopied && <p role="status">{t('treeSettings.linkCopied')}</p>}
      <div className={styles.linkActions}>
        <Button variant="primary" onClick={invitationLinkSharing.onCopy}>
          {t('treeSettings.copyLink')}
        </Button>
        {invitationLinkSharing.canShare && <Button onClick={invitationLinkSharing.onShare}>{t('treeSettings.shareLink')}</Button>}
      </div>
    </div>
  );
}
