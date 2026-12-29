import type {
  FieldError,
  FieldErrors,
  FieldValues,
  Resolver,
} from "react-hook-form";

interface SafeParseIssue {
  code: string;
  message: string;
  path: ReadonlyArray<PropertyKey>;
}

type SafeParseResult =
  | { success: true; data: unknown }
  | { success: false; error: { issues: ReadonlyArray<SafeParseIssue> } };

interface SafeParseSchema {
  safeParse(value: unknown): SafeParseResult;
}

/**
 * Minimal Zod -> React Hook Form adapter so we do not add an extra package
 * outside architecture.md section 2. Reports the first issue per field.
 */
export function createZodResolver<TFieldValues extends FieldValues>(
  schema: SafeParseSchema,
): Resolver<TFieldValues> {
  return (values) => {
    const parsed = schema.safeParse(values);
    if (parsed.success) {
      return { values: parsed.data as TFieldValues, errors: {} };
    }

    const errors: FieldErrors<TFieldValues> = {};
    const errorMap = errors as unknown as Record<string, FieldError>;

    for (const issue of parsed.error.issues) {
      const key =
        issue.path.length === 0 ? "root" : issue.path.map(String).join(".");
      if (!(key in errorMap)) {
        errorMap[key] = { type: issue.code, message: issue.message };
      }
    }

    return { values: {}, errors };
  };
}
