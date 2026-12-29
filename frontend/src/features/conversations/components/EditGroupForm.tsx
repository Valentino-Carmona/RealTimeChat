import { type FormEvent, type KeyboardEvent, useId, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useUpdateGroup } from "@/features/conversations/api";
import {
  GROUP_DESCRIPTION_MAX_LENGTH,
  GROUP_NAME_MAX_LENGTH,
  countCodePoints,
  validateGroupDescription,
  validateGroupName,
} from "@/features/conversations/group-validation";
import type { GroupDetailResponse } from "@/features/conversations/types";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";

export interface EditGroupFormProps {
  group: GroupDetailResponse;
  onCancel: () => void;
  onSaved: (updatedGroup: GroupDetailResponse) => void;
}

export function EditGroupForm({ group, onCancel, onSaved }: EditGroupFormProps) {
  const updateGroup = useUpdateGroup(group.id);
  const nameInputId = useId();
  const nameErrorId = useId();
  const descInputId = useId();
  const descErrorId = useId();

  const [name, setName] = useState(group.name);
  const [description, setDescription] = useState(group.description ?? "");
  const [nameError, setNameError] = useState<string | null>(null);
  const [descriptionError, setDescriptionError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);

  if (group.viewer_role !== "admin") {
    return null;
  }

  const isPending = updateGroup.isPending;
  const trimmedNameLength = countCodePoints(name.trim());
  const normalizedDescLength = countCodePoints(
    description.replace(/\r\n/g, "\n").replace(/\r/g, "\n").trim(),
  );

  const handleKeyDown = (event: KeyboardEvent<HTMLFormElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      if (!isPending) {
        onCancel();
      }
    }
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (isPending) {
      return;
    }

    const nameResult = validateGroupName(name);
    const descResult = validateGroupDescription(description);
    setNameError(nameResult.error);
    setDescriptionError(descResult.error);
    setSubmitError(null);

    if (nameResult.error || descResult.error) {
      return;
    }

    try {
      const result = await updateGroup.mutateAsync({
        name: nameResult.value,
        description: descResult.value,
      });
      onSaved(result.group);
    } catch (error) {
      if (error instanceof ApiError) {
        const fieldNameError = error.fieldErrors?.name?.[0] ?? null;
        const fieldDescError = error.fieldErrors?.description?.[0] ?? null;
        if (fieldNameError) {
          setNameError(fieldNameError);
        }
        if (fieldDescError) {
          setDescriptionError(fieldDescError);
        }
        if (!fieldNameError && !fieldDescError) {
          setSubmitError(error.message);
        }
      } else {
        setSubmitError(
          "Could not save group details right now. Please check your connection and try again.",
        );
      }
    }
  };

  return (
    <form
      onSubmit={(event) => {
        void handleSubmit(event);
      }}
      onKeyDown={handleKeyDown}
      noValidate
      className="flex flex-col gap-4"
    >
      {submitError && (
        <Alert variant="destructive" role="alert">
          {submitError}
        </Alert>
      )}

      <div className="flex flex-col gap-1.5">
        <div className="flex items-baseline justify-between gap-2">
          <Label htmlFor={nameInputId}>Group name</Label>
          <span
            className={cn(
              "text-xs tabular-nums",
              trimmedNameLength > GROUP_NAME_MAX_LENGTH
                ? "font-medium text-destructive-text"
                : "text-muted-foreground",
            )}
          >
            {trimmedNameLength} / {GROUP_NAME_MAX_LENGTH}
          </span>
        </div>
        <Input
          id={nameInputId}
          type="text"
          value={name}
          disabled={isPending}
          aria-invalid={nameError ? true : undefined}
          aria-describedby={nameError ? nameErrorId : undefined}
          onChange={(event) => {
            setName(event.target.value);
            if (nameError) {
              setNameError(null);
            }
            if (submitError) {
              setSubmitError(null);
            }
          }}
          className="min-h-11"
        />
        {nameError && (
          <p id={nameErrorId} className="text-xs font-medium text-destructive-text">
            {nameError}
          </p>
        )}
      </div>

      <div className="flex flex-col gap-1.5">
        <div className="flex items-baseline justify-between gap-2">
          <Label htmlFor={descInputId}>Description (optional)</Label>
          <span
            className={cn(
              "text-xs tabular-nums",
              normalizedDescLength > GROUP_DESCRIPTION_MAX_LENGTH
                ? "font-medium text-destructive-text"
                : "text-muted-foreground",
            )}
          >
            {normalizedDescLength} / {GROUP_DESCRIPTION_MAX_LENGTH}
          </span>
        </div>
        <textarea
          id={descInputId}
          rows={3}
          value={description}
          disabled={isPending}
          aria-invalid={descriptionError ? true : undefined}
          aria-describedby={descriptionError ? descErrorId : undefined}
          placeholder="Add a description for this group"
          onChange={(event) => {
            setDescription(event.target.value);
            if (descriptionError) {
              setDescriptionError(null);
            }
            if (submitError) {
              setSubmitError(null);
            }
          }}
          className="w-full resize-y rounded-md border border-input bg-background px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50"
        />
        {descriptionError && (
          <p id={descErrorId} className="text-xs font-medium text-destructive-text">
            {descriptionError}
          </p>
        )}
      </div>

      <div className="flex flex-col-reverse gap-2 pt-1 sm:flex-row sm:justify-end">
        <Button
          type="button"
          variant="outline"
          disabled={isPending}
          onClick={onCancel}
          className="min-h-11 w-full sm:w-auto"
        >
          Cancel
        </Button>
        <Button type="submit" disabled={isPending} className="min-h-11 w-full sm:w-auto">
          {isPending ? "Saving..." : "Save changes"}
        </Button>
      </div>
    </form>
  );
}
