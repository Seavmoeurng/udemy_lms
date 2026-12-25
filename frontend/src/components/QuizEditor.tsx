"use client";

import React, { useEffect, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { ApiError, apiRequest } from "@/lib/api";
import type { QuizEditorResponse, QuizQuestionWithAnswer } from "@/lib/types";

const MIN_OPTIONS = 2;
const MAX_OPTIONS = 10;

function newQuestion(existing: QuizQuestionWithAnswer[]): QuizQuestionWithAnswer {
  const used = new Set(existing.map((q) => q.id));
  let n = existing.length + 1;
  while (used.has(`q${n}`)) n += 1;
  return { id: `q${n}`, question: "", options: ["", ""], correct_index: 0 };
}

function findProblem(questions: QuizQuestionWithAnswer[], passingScore: number): string | null {
  if (!Number.isInteger(passingScore) || passingScore < 1 || passingScore > 100) {
    return "Passing score must be a whole number from 1 to 100.";
  }
  for (const [i, q] of questions.entries()) {
    if (!q.question.trim()) return `Question ${i + 1} has no text.`;
    if (q.options.some((o) => !o.trim())) return `Question ${i + 1} has an empty answer.`;
    const distinct = new Set(q.options.map((o) => o.trim()));
    if (distinct.size !== q.options.length) return `Question ${i + 1} has duplicate answers.`;
  }
  return null;
}

/** Mount with a `key` of the lecture ID so each lecture starts from its own quiz. */
export function QuizEditor({
  lectureId,
  lectureTitle,
  onClose,
  onSaved,
}: {
  lectureId: string;
  lectureTitle: string;
  onClose: () => void;
  onSaved: (questionCount: number) => void;
}) {
  const [questions, setQuestions] = useState<QuizQuestionWithAnswer[]>([]);
  const [passingScore, setPassingScore] = useState("70");
  const [ready, setReady] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    apiRequest<QuizEditorResponse>(`/lectures/${lectureId}/quiz`)
      .then((quiz) => {
        if (cancelled) return;
        setQuestions(quiz.questions);
        setPassingScore(String(quiz.passing_score));
        setReady(true);
      })
      .catch((err) => {
        if (cancelled) return;
        if (err instanceof ApiError && err.status === 404) {
          setQuestions([newQuestion([])]);
          setReady(true);
          return;
        }
        // Stay read-only: saving now could overwrite questions that failed to load.
        setError(err instanceof ApiError ? err.detail : "Could not load this quiz.");
      });
    return () => {
      cancelled = true;
    };
  }, [lectureId]);

  const updateQuestion = (index: number, patch: Partial<QuizQuestionWithAnswer>) => {
    setDirty(true);
    setQuestions((prev) => prev.map((q, i) => (i === index ? { ...q, ...patch } : q)));
  };

  const removeOption = (index: number, optIdx: number) => {
    const q = questions[index];
    let correct = q.correct_index;
    if (optIdx < correct) correct -= 1;
    else if (optIdx === correct) correct = 0;
    updateQuestion(index, {
      options: q.options.filter((_, i) => i !== optIdx),
      correct_index: correct,
    });
  };

  const requestClose = () => {
    if (saving) return;
    if (dirty && !window.confirm("Discard your unsaved quiz changes?")) return;
    onClose();
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const score = Number(passingScore);
    const problem = findProblem(questions, score);
    if (problem) {
      setError(problem);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await apiRequest(`/lectures/${lectureId}/quiz`, {
        method: "PUT",
        body: JSON.stringify({ questions_payload: questions, passing_score: score }),
      });
      onSaved(questions.length);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Could not save this quiz.");
      setSaving(false);
    }
  };

  return (
    <Dialog open onClose={requestClose} title={`Quiz questions: ${lectureTitle}`}>
      {error ? (
        <p role="alert" className="mb-4 border border-red-300 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </p>
      ) : null}
      {!ready ? (
        error ? null : <p className="text-sm text-[var(--udemy-muted)]">Loading quiz...</p>
      ) : (
        <form onSubmit={handleSave} noValidate className="space-y-5">
          <label className="flex items-center gap-3 text-sm font-semibold">
            Passing score (%)
            <Input
              type="number"
              min={1}
              max={100}
              value={passingScore}
              onChange={(e) => {
                setDirty(true);
                setPassingScore(e.target.value);
              }}
              className="w-24"
            />
          </label>

          {questions.map((q, index) => (
            <fieldset
              key={q.id}
              className="space-y-3 border border-[var(--udemy-border)] bg-[var(--udemy-surface)] p-4"
            >
              <div className="flex items-center justify-between gap-3">
                <span className="text-sm font-bold">Question {index + 1}</span>
                <button
                  type="button"
                  disabled={questions.length === 1}
                  onClick={() => {
                    setDirty(true);
                    setQuestions((prev) => prev.filter((_, i) => i !== index));
                  }}
                  aria-label={`Remove question ${index + 1}`}
                  className="p-1 text-[var(--udemy-muted)] hover:text-red-700 disabled:opacity-30"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
              <Input
                value={q.question}
                maxLength={1000}
                onChange={(e) => updateQuestion(index, { question: e.target.value })}
                placeholder="What do you want to ask?"
                aria-label={`Question ${index + 1} text`}
              />
              <p className="text-xs text-[var(--udemy-muted)]">Select the correct answer.</p>
              {q.options.map((option, optIdx) => (
                <div key={optIdx} className="flex items-center gap-2">
                  <input
                    type="radio"
                    name={`correct_${q.id}`}
                    checked={q.correct_index === optIdx}
                    onChange={() => updateQuestion(index, { correct_index: optIdx })}
                    aria-label={`Answer ${optIdx + 1} of question ${index + 1} is correct`}
                  />
                  <Input
                    value={option}
                    maxLength={1000}
                    onChange={(e) =>
                      updateQuestion(index, {
                        options: q.options.map((o, i) => (i === optIdx ? e.target.value : o)),
                      })
                    }
                    placeholder={`Answer ${optIdx + 1}`}
                    aria-label={`Question ${index + 1}, answer ${optIdx + 1}`}
                  />
                  <button
                    type="button"
                    disabled={q.options.length <= MIN_OPTIONS}
                    onClick={() => removeOption(index, optIdx)}
                    aria-label={`Remove answer ${optIdx + 1} from question ${index + 1}`}
                    className="p-1 text-[var(--udemy-muted)] hover:text-red-700 disabled:opacity-30"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={q.options.length >= MAX_OPTIONS}
                onClick={() => updateQuestion(index, { options: [...q.options, ""] })}
              >
                <Plus className="mr-1 h-3.5 w-3.5" /> Add answer
              </Button>
            </fieldset>
          ))}

          <div className="flex flex-wrap justify-between gap-3">
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                setDirty(true);
                setQuestions((prev) => [...prev, newQuestion(prev)]);
              }}
            >
              <Plus className="mr-1.5 h-4 w-4" /> Add question
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "Saving..." : "Save quiz"}
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
