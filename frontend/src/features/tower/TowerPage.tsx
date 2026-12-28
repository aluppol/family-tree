import { type ReactElement, useCallback, useMemo, useRef, useState } from 'react';
import { LoadingState } from '../../design/components';
import { useMediaQuery } from '../../hooks/useMediaQuery';
import { useT } from '../../i18n/languageContext';
import { useTreeId } from '../family-tree/useTreeId';
import { fullName } from '../people/personName';
import { usePersonIdParam } from '../people/usePersonIdParam';
import { NotFoundView } from '../shell/NotFoundPage';
import { PageError } from '../shell/PageStates';
import { useDocumentTitle } from '../shell/useDocumentTitle';
import { type TowerGraph, childrenOf, indexTreeGraph, parentsOf, spousesOf } from './layout/towerGraph';
import { layoutTower } from './layout/towerLayout';
import type { TowerLayout, TowerNode } from './layout/towerTypes';
import type { Relatives } from './PersonPanel';
import type { TowerScene } from './scene/sceneTypes';
import { useTreeGraph } from './treeGraphQueries';
import { useGestureHint } from './useGestureHint';
import { useTowerExplorer } from './useTowerExplorer';
import { type TowerDisplay, type TowerRotation, TowerView } from './TowerView';

export const NARROW_SCREEN = '(max-width: 40rem)';
export const TOUCH_SCREEN = '(pointer: coarse)';
export const REDUCED_MOTION = '(prefers-reduced-motion: reduce)';

export function TowerPage(): ReactElement {
  const treeId = useTreeId();
  const personId = usePersonIdParam();
  return personId === null ? <NotFoundView treeId={treeId} /> : <TowerScreen treeId={treeId} personId={personId} />;
}

function TowerScreen({ treeId, personId }: { treeId: number; personId: number }): ReactElement {
  const t = useT();
  const treeGraph = useTreeGraph(treeId);
  const graph = useMemo(() => (treeGraph.data === undefined ? undefined : indexTreeGraph(treeGraph.data)), [treeGraph.data]);
  const layout = useMemo(() => (graph === undefined ? undefined : layoutTower(graph)), [graph]);
  const node = layout?.nodes.get(personId);
  useDocumentTitle(node === undefined ? null : t('tower.titleOf', { name: fullName(t, node.person) }));
  if (treeGraph.isLoadingError) {
    return <PageError error={treeGraph.error} onRetry={treeGraph.refetch} />;
  }
  if (graph === undefined || layout === undefined) {
    return <LoadingState label={t('tower.building')} />;
  }
  return node === undefined ? <NotFoundView treeId={treeId} /> : <TowerExplorerScreen treeId={treeId} graph={graph} layout={layout} node={node} />;
}

interface TowerExplorerScreenProps {
  treeId: number;
  graph: TowerGraph;
  layout: TowerLayout;
  node: TowerNode;
}

function TowerExplorerScreen({ treeId, graph, layout, node }: TowerExplorerScreenProps): ReactElement {
  const explorer = useTowerExplorer(treeId, graph, node.person.id);
  const display = useTowerDisplay();
  const rotation = useRotation(display);
  const hint = useGestureHint();
  const sceneRef = useRef<TowerScene | null>(null);
  const relatives = useMemo(() => relativesOf(graph, node.person.id), [graph, node]);
  return <TowerView treeId={treeId} graph={graph} layout={layout} node={node} relatives={relatives} explorer={explorer} display={display} rotation={rotation} hint={hint} sceneRef={sceneRef} />;
}

function useTowerDisplay(): TowerDisplay {
  const isNarrow = useMediaQuery(NARROW_SCREEN);
  const isTouch = useMediaQuery(TOUCH_SCREEN);
  const isReducedMotion = useMediaQuery(REDUCED_MOTION);
  return useMemo(() => ({ isNarrow, isTouch, isReducedMotion }), [isNarrow, isTouch, isReducedMotion]);
}

function useRotation(display: TowerDisplay): TowerRotation {
  const [isRotating, setRotating] = useState(() => !display.isNarrow && !display.isReducedMotion);
  const toggle = useCallback(() => {
    setRotating((isOn) => !isOn);
  }, []);
  const stop = useCallback(() => {
    setRotating(false);
  }, []);
  return { isRotating, toggle, stop };
}

function relativesOf(graph: TowerGraph, personId: number): Relatives {
  const peopleWith = (ids: readonly number[]) =>
    ids.flatMap((relativeId) => {
      const relative = graph.people.get(relativeId);
      return relative === undefined ? [] : [relative];
    });
  return { parents: peopleWith(parentsOf(graph, personId)), spouses: peopleWith(spousesOf(graph, personId)), children: peopleWith(childrenOf(graph, personId)) };
}
