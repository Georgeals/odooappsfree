/** @odoo-module **/

import { registry } from "@web/core/registry";
import { WebsiteHistoryDialog } from "../components/history_dialog/history_dialog";

registry.category("website_custom_menus").add("website_page_history.menu_restore_history", {
    Component: WebsiteHistoryDialog,
    isDisplayed: (env) => {
        const website = env.services.website;
        return (
            !!website?.currentWebsite &&
            website.isRestrictedEditor &&
            (
                (!!website.currentWebsite.metadata?.mainObject &&
                 website.currentWebsite.metadata.mainObject.model === "website.page") ||
                !!website.currentWebsite.metadata?.viewXmlid
            )
        );
    },
    getProps: async ({ orm, website }) => {
        const mainObject = website.currentWebsite.metadata?.mainObject;
        const path = website.currentLocation || website.currentWebsite.metadata?.path || "/";
        const websiteId = website.currentWebsite.id;
        const viewXmlid = website.currentWebsite.metadata?.viewXmlid;
        const lang = website.currentWebsite.metadata?.lang || website.currentWebsite.lang;

        const pageData = await orm.call(
            "website.page",
            "get_page_history_data_for_frontend",
            [],
            {
                website_id: websiteId,
                main_object_model: mainObject?.model,
                main_object_id: mainObject?.id,
                view_xmlid: viewXmlid,
                path: path,
                lang: lang,
            }
        );

        return {
            pageId: pageData.page_id,
            viewId: pageData.view_id,
            pageName: pageData.page_name,
            websiteId: websiteId,
            path: path,
            lang: lang,
            historyMetadata: pageData.revisions || [],
            currentContent: pageData.current_content || "",
        };
    },
});
