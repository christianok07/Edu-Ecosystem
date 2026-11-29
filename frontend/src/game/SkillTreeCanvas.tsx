import Phaser from "phaser";
import { useEffect, useRef } from "react";
import type { ConceptGraphResponse } from "../types/api";
import { SkillTreeScene } from "./SkillTreeScene";

export function SkillTreeCanvas({
  graph,
  onSelectConcept,
}: {
  graph: ConceptGraphResponse;
  onSelectConcept: (conceptId: string) => void;
}) {
  const hostRef = useRef<HTMLDivElement>(null);
  const selectRef = useRef(onSelectConcept);
  selectRef.current = onSelectConcept;

  useEffect(() => {
    if (!hostRef.current) return;
    const scene = new SkillTreeScene();
    const game = new Phaser.Game({
      type: Phaser.AUTO,
      parent: hostRef.current,
      width: 900,
      height: 430,
      transparent: true,
      banner: false,
      scale: {
        mode: Phaser.Scale.RESIZE,
        autoCenter: Phaser.Scale.CENTER_BOTH,
        width: 900,
        height: 430,
      },
      scene: [scene],
    });
    game.events.once(Phaser.Core.Events.READY, () => {
      (game.scene.getScene("SkillTreeScene") as SkillTreeScene).setGraph(
        graph,
        (id: string) => selectRef.current(id)
      );
    });
    return () => game.destroy(true);
  }, [graph]);

  return (
    <div
      ref={hostRef}
      aria-label="Interactive concept skill tree. Use the concept buttons below to select a concept."
      className="h-[430px] w-full overflow-hidden rounded-xl bg-gradient-to-b from-slate-50 to-white"
      role="img"
    />
  );
}
