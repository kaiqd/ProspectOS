import { useState } from "react"
import { useMutation } from "@tanstack/react-query"
import { Bot, Loader2 } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { leadsService } from "@/services/leadsService"
import type { LeadForaDoLote, LoteOpenBot } from "@/types/openbot"

const CHAVE_FINAL = "prospectos.openbot.final"
const CHAVE_CAMPANHA = "prospectos.openbot.campanha"
const NOME_ARQUIVO = "contatos-whatsapp.json"

function baixarJson(lote: LoteOpenBot) {
  const blob = new Blob([JSON.stringify(lote, null, 2) + "\n"], { type: "application/json" })
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = NOME_ARQUIVO
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

// "2 sem telefone válido, 1 recusou contato"
function resumirIgnorados(ignorados: LeadForaDoLote[]) {
  const porMotivo = new Map<string, number>()
  for (const { motivo } of ignorados) porMotivo.set(motivo, (porMotivo.get(motivo) ?? 0) + 1)
  return Array.from(porMotivo, ([motivo, total]) => `${total} ${motivo}`).join(", ")
}

interface LoteOpenBotDialogProps {
  placeIds: string[]
}

export function LoteOpenBotDialog({ placeIds }: LoteOpenBotDialogProps) {
  const [aberto, setAberto] = useState(false)
  const [finalDoNumero, setFinalDoNumero] = useState(() => localStorage.getItem(CHAVE_FINAL) ?? "")
  const [campanha, setCampanha] = useState(() => localStorage.getItem(CHAVE_CAMPANHA) ?? "")

  const finalValido = /^\d{4}$/.test(finalDoNumero)

  const gerar = useMutation({
    mutationFn: () => leadsService.gerarLoteOpenBot(placeIds, finalDoNumero, campanha.trim()),
    onSuccess: ({ lote, ignorados }) => {
      localStorage.setItem(CHAVE_FINAL, finalDoNumero)
      localStorage.setItem(CHAVE_CAMPANHA, campanha.trim())
      baixarJson(lote)
      toast.success(`Lote com ${lote.contatos.length} contato(s) baixado como ${NOME_ARQUIVO}.`, {
        description: ignorados.length
          ? `Ficaram de fora: ${resumirIgnorados(ignorados)}.`
          : undefined,
      })
      setAberto(false)
    },
    onError: (erro: Error) => toast.error(erro.message),
  })

  return (
    <Dialog open={aberto} onOpenChange={setAberto}>
      <DialogTrigger asChild>
        <Button size="sm" variant="outline">
          <Bot className="size-4" />
          Lote OpenBot
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Gerar lote para o OpenBot</DialogTitle>
          <DialogDescription>
            Baixa um {NOME_ARQUIVO} com os {placeIds.length} lead(s) selecionado(s), pronto para o
            cadastrar-contatos.py liberar esses números no WhatsApp do OpenBot. Quem não tem
            telefone válido, recusou ou foi ignorado fica de fora.
          </DialogDescription>
        </DialogHeader>

        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault()
            if (finalValido && !gerar.isPending) gerar.mutate()
          }}
        >
          <div className="space-y-1.5">
            <Label htmlFor="openbot-final">Final do número do OpenBot</Label>
            <Input
              id="openbot-final"
              inputMode="numeric"
              placeholder="4 últimos dígitos"
              value={finalDoNumero}
              onChange={(e) => setFinalDoNumero(e.target.value.replace(/\D/g, "").slice(0, 4))}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="openbot-campanha">Campanha (opcional)</Label>
            <Input
              id="openbot-campanha"
              maxLength={60}
              placeholder="ex.: arenas"
              value={campanha}
              onChange={(e) => setCampanha(e.target.value)}
            />
            <p className="text-xs text-muted-foreground">
              Vai junto no arquivo para o agente saber qual abordagem usar.
            </p>
          </div>

          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => setAberto(false)}>
              Cancelar
            </Button>
            <Button type="submit" disabled={!finalValido || gerar.isPending}>
              {gerar.isPending && <Loader2 className="size-4 animate-spin" />}
              Baixar lote
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
