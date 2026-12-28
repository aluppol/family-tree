import type { ReactElement } from 'react';
import { Button, CardSection, Icon } from '../../design/components';
import { useT } from '../../i18n/languageContext';
import styles from './TreeSettings.module.scss';

export interface LeavingChoices {
  canLeave: boolean;
  canHandOver: boolean;
  canDelete: boolean;
  onLeave: () => void;
  onHandOver: () => void;
  onDelete: () => void;
}

export interface LeavingSectionProps {
  leaving: LeavingChoices;
}

export function LeavingSection({ leaving }: LeavingSectionProps): ReactElement {
  const t = useT();
  return (
    <CardSection title={t('treeSettings.leavingSection')}>
      <div className={styles.leavingActions}>
        {leaving.canLeave && (
          <Button variant="danger" onClick={leaving.onLeave}>
            {t('treeSettings.leave')}
          </Button>
        )}
        {leaving.canHandOver && (
          <Button variant="danger" onClick={leaving.onHandOver}>
            {t('treeSettings.handOver')}
          </Button>
        )}
        {leaving.canDelete && (
          <Button variant="danger" onClick={leaving.onDelete}>
            <Icon name="trash" />
            {t('treeSettings.delete')}
          </Button>
        )}
      </div>
    </CardSection>
  );
}
