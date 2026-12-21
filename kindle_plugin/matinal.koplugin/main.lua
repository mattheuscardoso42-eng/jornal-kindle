local InfoMessage = require("ui/widget/infomessage")
local NetworkMgr = require("ui/network/manager")
local ReaderUI = require("apps/reader/readerui")
local UIManager = require("ui/uimanager")
local WidgetContainer = require("ui/widget/container/widgetcontainer")
local http = require("socket.http")
local json = require("json")
local lfs = require("libs/libkoreader-lfs")
local logger = require("logger")
local ltn12 = require("ltn12")
local socket = require("socket")
local socketutil = require("socketutil")
local _ = require("gettext")

-- Carrega config.lua da pasta do próprio plugin
local plugin_dir = debug.getinfo(1, "S").source:match("@(.*/)")
local cfg_ok, cfg = pcall(dofile, (plugin_dir or "") .. "config.lua")
if not cfg_ok or type(cfg) ~= "table" then
    cfg = {
        base_url = "https://mattheuscardoso42-eng.github.io/jornal-kindle",
        dest_dir = "/mnt/us/documents/Jornal",
        auto_sync_on_start = true,
        auto_open_new = true,
    }
end

local Matinal = WidgetContainer:extend{
    name = "matinal",
    is_doc_only = false,
}

local _checked_this_session = false

local function http_get_lua(url)
    local chunks = {}
    socketutil:set_timeout(socketutil.FILE_BLOCK_TIMEOUT, socketutil.FILE_TOTAL_TIMEOUT)
    local ok, code, headers, status = pcall(function()
        return socket.skip(1, http.request{
            url = url,
            method = "GET",
            sink = ltn12.sink.table(chunks),
            redirect = true,
            headers = {
                ["User-Agent"] = "KOReader-Matinal/1.0",
            },
        })
    end)
    socketutil:reset_timeout()
    if ok and tonumber(code) == 200 then
        return table.concat(chunks), nil
    end
    return nil, tostring(code or status or "erro de conexão")
end

local function http_get_curl(url)
    -- Fallback usando curl/wget nativo do Kindle caso LuaSec tenha algum bloqueio de TLS
    local tmp = "/tmp/matinal_dl.tmp"
    local safe_url = url:gsub("'", "")
    local cmd = string.format("curl -fsSL --max-time 25 -o '%s' '%s' 2>/dev/null", tmp, safe_url)
    local rc = os.execute(cmd)
    if rc == 0 or rc == true then
        local f = io.open(tmp, "rb")
        if f then
            local data = f:read("*a")
            f:close()
            os.remove(tmp)
            if data and #data > 0 then
                return data, nil
            end
        end
    end
    return nil, "falha no curl"
end

local function http_get(url)
    local data, err = http_get_lua(url)
    if data then
        return data, nil
    end
    logger.warn("Matinal: http_get_lua falhou (", err, "), tentando curl...")
    local data2, err2 = http_get_curl(url)
    if data2 then
        return data2, nil
    end
    return nil, tostring(err) .. " / " .. tostring(err2)
end

local function ensure_dir(path)
    if lfs.attributes(path, "mode") ~= "directory" then
        lfs.mkdir(path)
    end
end

local function file_exists(path)
    return lfs.attributes(path, "mode") == "file"
end

function Matinal:init()
    self.ui.menu:registerToMainMenu(self)

    if cfg.auto_sync_on_start and not _checked_this_session then
        _checked_this_session = true
        UIManager:scheduleIn(2.5, function()
            if NetworkMgr:isOnline() then
                self:syncNewspaper(true)
            end
        end)
    end
end

function Matinal:addToMainMenu(menu_items)
    menu_items.matinal_sync = {
        text = _("Baixar Matinal de Hoje"),
        sorting_hint = "more_tools",
        callback = function()
            NetworkMgr:runWhenOnline(function()
                self:syncNewspaper(false)
            end)
        end,
    }
end

function Matinal:syncNewspaper(silent)
    local base = (cfg.base_url or ""):gsub("/+$", "")
    local meta_url = base .. "/latest.json"

    if not silent then
        UIManager:show(InfoMessage:new{
            text = _("Verificando edição de hoje do Matinal..."),
            timeout = 2,
        })
    end

    local body, err = http_get(meta_url)
    if not body then
        logger.warn("Matinal: falha ao baixar latest.json:", err)
        if not silent then
            UIManager:show(InfoMessage:new{
                text = _("Não foi possível conectar ao servidor do Matinal.\nErro: ") .. tostring(err) .. "\nURL: " .. meta_url,
            })
        end
        return
    end

    local ok_json, meta = pcall(json.decode, body)
    if not ok_json or type(meta) ~= "table" or not meta.arquivo then
        if not silent then
            UIManager:show(InfoMessage:new{
                text = _("Resposta inválida de latest.json."),
            })
        end
        return
    end

    ensure_dir(cfg.dest_dir)
    local dest_path = cfg.dest_dir .. "/" .. meta.arquivo

    if file_exists(dest_path) then
        if not silent then
            UIManager:show(InfoMessage:new{
                text = _("Edição de hoje já está no Kindle! Abrindo..."),
                timeout = 2,
            })
            ReaderUI:showReader(dest_path)
        end
        return
    end

    local epub_url = meta.url or meta.arquivo
    if not epub_url:match("^https?://") then
        epub_url = base .. "/" .. epub_url:gsub("^/+", "")
    end

    local epub_bytes, err_epub = http_get(epub_url)
    if not epub_bytes or #epub_bytes < 1000 then
        logger.warn("Matinal: falha ao baixar EPUB:", err_epub)
        if not silent then
            UIManager:show(InfoMessage:new{
                text = _("Erro ao baixar o EPUB: ") .. tostring(err_epub),
            })
        end
        return
    end

    local f, err_f = io.open(dest_path, "wb")
    if not f then
        if not silent then
            UIManager:show(InfoMessage:new{
                text = _("Erro ao salvar arquivo: ") .. tostring(err_f),
            })
        end
        return
    end
    f:write(epub_bytes)
    f:close()

    UIManager:show(InfoMessage:new{
        text = _("Matinal baixado com sucesso!\n") .. (meta.titulo or meta.arquivo),
        timeout = 3,
    })

    if cfg.auto_open_new or not silent then
        UIManager:scheduleIn(1, function()
            ReaderUI:showReader(dest_path)
        end)
    end
end

return Matinal
