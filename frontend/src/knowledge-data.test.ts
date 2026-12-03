import { describe, expect, it } from "vitest";
import { glossary, quizzes, tools, trackNames } from "./knowledge-data";

describe("knowledge content", () => {
  it("has at least four learning tracks", () => {
    expect(trackNames.length).toBeGreaterThanOrEqual(4);
  });

  it("gives every track at least seven questions with valid answers", () => {
    for (const track of trackNames) {
      const questions = quizzes[track];
      expect(questions.length, track).toBeGreaterThanOrEqual(7);
      for (const question of questions) {
        expect(question.options.length).toBeGreaterThanOrEqual(3);
        expect(question.correct).toBeGreaterThanOrEqual(0);
        expect(question.correct).toBeLessThan(question.options.length);
        expect(question.explanation.length).toBeGreaterThan(20);
      }
    }
  });

  it("has a glossary and a tools list with no empty entries", () => {
    expect(glossary.length).toBeGreaterThanOrEqual(15);
    for (const [term, meaning] of glossary) expect(term && meaning).toBeTruthy();
    for (const [name, why, area] of tools) expect(name && why && area).toBeTruthy();
  });
});
