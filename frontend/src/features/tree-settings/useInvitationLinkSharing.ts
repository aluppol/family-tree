import { useState } from 'react';
import { ClientRejection } from '../../api/errorKind';

type LinkCopying = 'not-copied' | 'copied' | 'refused';

export interface InvitationLinkSharing {
  canShare: boolean;
  isCopied: boolean;
  copyRefusal: ClientRejection | null;
  onCopy: () => void;
  onShare: () => void;
}

export function useInvitationLinkSharing(link: string, treeName: string): InvitationLinkSharing {
  const [linkCopying, setLinkCopying] = useState<LinkCopying>('not-copied');
  function handleCopy(): void {
    void navigator.clipboard.writeText(link).then(
      () => { setLinkCopying('copied'); },
      () => { setLinkCopying('refused'); },
    );
  }
  function handleShare(): void {
    void navigator.share({ title: treeName, url: link }).catch(() => undefined);
  }
  return {
    canShare: 'share' in navigator,
    isCopied: linkCopying === 'copied',
    copyRefusal: linkCopying === 'refused' ? new ClientRejection('treeSettings.copyFailed') : null,
    onCopy: handleCopy,
    onShare: handleShare,
  };
}
