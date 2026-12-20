import { useMutation, useQueryClient, type QueryKey } from '@tanstack/react-query';
import { useRef, useState } from 'react';

import { ApiError, apiRequest, newIdempotencyKey, type RequestOptions } from './api';

/**
 * A write to the API with:
 * - one Idempotency-Key per logical submission (kept for retries, renewed after success)
 * - field errors exposed for the form, a general message for everything else
 * - cache invalidation of the given keys on success
 */
export function useApiMutation<TBody, TResult>(
  method: NonNullable<RequestOptions['method']>,
  path: string | ((body: TBody) => string),
  invalidate: QueryKey[] = [],
) {
  const queryClient = useQueryClient();
  const keyRef = useRef(newIdempotencyKey());
  const [fieldErrors, setFieldErrors] = useState<Record<string, string[]>>({});
  const [formError, setFormError] = useState<string>();

  const mutation = useMutation<TResult, ApiError, TBody>({
    mutationFn: (body) =>
      apiRequest<TResult>(typeof path === 'function' ? path(body) : path, {
        method,
        body: body === undefined ? undefined : body,
        idempotencyKey: keyRef.current,
      }),
    onMutate: () => {
      setFieldErrors({});
      setFormError(undefined);
    },
    onSuccess: async () => {
      keyRef.current = newIdempotencyKey();
      await Promise.all(invalidate.map((key) => queryClient.invalidateQueries({ queryKey: key })));
    },
    onError: (error) => {
      const fields = { ...error.fields };
      const general = fields.__all__;
      delete fields.__all__;
      setFieldErrors(fields);
      if (Object.keys(fields).length === 0 || general) {
        setFormError(general?.join(' ') ?? error.message);
      }
      // A different body must not reuse the key; validation and conflict errors are final.
      if (!error.isNetwork) keyRef.current = newIdempotencyKey();
    },
  });

  const reset = () => {
    setFieldErrors({});
    setFormError(undefined);
    mutation.reset();
  };

  return { ...mutation, fieldErrors, formError, reset };
}
