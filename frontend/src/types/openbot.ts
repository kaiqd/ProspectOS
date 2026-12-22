// Lote de contatos para a lista "Quem pode escrever" do WhatsApp do OpenBot,
// no formato lido por output/openbot/cadastrar-contatos.py

export interface ContatoLoteOpenBot {
  nome: string
  telefone: string
  place_id: string
  cidade: string
  categoria: string
  nicho: string
  status: string
  site: string
  instagram: string
}

export interface LoteOpenBot {
  final_do_numero_vinculado: string
  gerado_em: string
  campanha?: string
  contatos: ContatoLoteOpenBot[]
}

export interface LeadForaDoLote {
  place_id: string
  nome: string | null
  motivo: string
}

export interface RespostaLoteOpenBot {
  lote: LoteOpenBot
  ignorados: LeadForaDoLote[]
}
