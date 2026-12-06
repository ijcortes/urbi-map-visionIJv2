import { createFileRoute, redirect } from '@tanstack/react-router'

// /negocios no existe como página propia: la landing para dueños de negocio es /negocios/unirse.
export const Route = createFileRoute('/negocios/')({
  beforeLoad: () => {
    throw redirect({ to: '/negocios/unirse', replace: true })
  },
})
